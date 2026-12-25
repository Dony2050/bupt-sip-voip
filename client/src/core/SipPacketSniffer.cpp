#include "SipPacketSniffer.h"

#include <QDateTime>

#include <pjsua-lib/pjsua.h>

#include <atomic>
#include <cstring>
#include <mutex>

namespace bupt {

namespace {

std::mutex g_snifferMutex;
SipPacketSniffer::PacketCallback g_packetCallback;
std::atomic<int> g_packetCounter{0};

QString pjStrToQString(const pj_str_t& s) {
    if (!s.ptr || s.slen <= 0) {
        return {};
    }
    return QString::fromUtf8(s.ptr, static_cast<int>(s.slen));
}

QString formatTransportLocalAddr(pjsip_transport* tp) {
    if (!tp) {
        return QStringLiteral("local");
    }
    const QString host = pjStrToQString(tp->local_name.host);
    if (!host.isEmpty() && tp->local_name.port > 0) {
        return QStringLiteral("%1:%2").arg(host).arg(tp->local_name.port);
    }
    char addrBuf[PJ_INET6_ADDRSTRLEN + 16];
    pj_bzero(addrBuf, sizeof(addrBuf));
    if (pj_sockaddr_has_addr(&tp->local_addr)) {
        pj_sockaddr_print(&tp->local_addr, addrBuf, sizeof(addrBuf), 3);
        return QString::fromUtf8(addrBuf);
    }
    return QStringLiteral("local");
}

QString formatProtocol(pjsip_transport* tp) {
    if (tp && tp->type_name && tp->type_name[0] != '\0') {
        return QString::fromUtf8(tp->type_name).toUpper();
    }
    return QStringLiteral("UDP");
}

bool messageHasSdp(const pjsip_msg* msg, const QString& raw) {
    if (msg && msg->body) {
        const QString type = pjStrToQString(msg->body->content_type.type).toLower();
        const QString sub = pjStrToQString(msg->body->content_type.subtype).toLower();
        if (type == QStringLiteral("application") && sub == QStringLiteral("sdp")) {
            return true;
        }
    }
    return raw.contains(QStringLiteral("application/sdp"), Qt::CaseInsensitive) ||
           raw.contains(QStringLiteral("\r\nv=0\r\n")) ||
           raw.contains(QStringLiteral("\nv=0\n"));
}

QString extractCSeqMethod(const pjsip_msg* msg) {
    if (!msg) {
        return {};
    }
    const auto* cseq = static_cast<const pjsip_cseq_hdr*>(
        pjsip_msg_find_hdr(msg, PJSIP_H_CSEQ, nullptr));
    if (!cseq) {
        return {};
    }
    return pjStrToQString(cseq->method.name);
}

QString extractRequestTarget(const pjsip_msg* msg) {
    if (!msg || msg->type != PJSIP_REQUEST_MSG || !msg->line.req.uri) {
        return {};
    }
    char uriBuf[256];
    const int len = pjsip_uri_print(PJSIP_URI_IN_REQ_URI, msg->line.req.uri, uriBuf, sizeof(uriBuf) - 1);
    if (len > 0) {
        uriBuf[len] = '\0';
        return QString::fromUtf8(uriBuf, len);
    }
    return {};
}

void fillCommonFields(SipPacketRecord& rec, const pjsip_msg* msg, bool outgoing) {
    rec.id = g_packetCounter.fetch_add(1, std::memory_order_relaxed) + 1;
    rec.timestamp = QDateTime::currentDateTime().toString(QStringLiteral("HH:mm:ss.zzz"));
    rec.outgoing = outgoing;
    rec.hasSdp = messageHasSdp(msg, rec.rawMessage);

    if (!msg) {
        const QString firstLine = rec.rawMessage.section(QStringLiteral("\r\n"), 0, 0).trimmed();
        rec.methodOrStatus = firstLine.section(QLatin1Char(' '), 0, 1);
        rec.summary = firstLine;
        return;
    }

    if (msg->type == PJSIP_REQUEST_MSG) {
        const QString method = pjStrToQString(msg->line.req.method.name);
        const QString target = extractRequestTarget(msg);
        rec.methodOrStatus = method;
        rec.summary = target.isEmpty() ? method : QStringLiteral("%1 %2").arg(method, target);
    } else {
        const int code = msg->line.status.code;
        const QString reason = pjStrToQString(msg->line.status.reason);
        const QString cseqMethod = extractCSeqMethod(msg);
        rec.methodOrStatus = reason.isEmpty() ? QString::number(code)
                                              : QStringLiteral("%1 %2").arg(code).arg(reason);
        rec.summary = cseqMethod.isEmpty()
                          ? rec.methodOrStatus
                          : QStringLiteral("%1 (%2)").arg(rec.methodOrStatus, cseqMethod);
    }

    if (rec.hasSdp) {
        rec.summary += QStringLiteral(" [SDP]");
    }
}

void emitRecord(const SipPacketRecord& rec) {
    SipPacketSniffer::PacketCallback cb;
    {
        std::lock_guard<std::mutex> lock(g_snifferMutex);
        cb = g_packetCallback;
    }
    if (cb) {
        cb(rec);
    }
}

void handleRx(pjsip_rx_data* rdata) {
    if (!rdata) {
        return;
    }

    SipPacketRecord rec;
    if (rdata->msg_info.msg_buf && rdata->msg_info.len > 0) {
        rec.rawMessage = QString::fromUtf8(rdata->msg_info.msg_buf, rdata->msg_info.len);
    } else if (rdata->pkt_info.len > 0) {
        rec.rawMessage = QString::fromUtf8(rdata->pkt_info.packet, static_cast<int>(rdata->pkt_info.len));
    }

    rec.srcAddr = QStringLiteral("%1:%2")
                      .arg(QString::fromUtf8(rdata->pkt_info.src_name))
                      .arg(rdata->pkt_info.src_port);
    rec.dstAddr = formatTransportLocalAddr(rdata->tp_info.transport);
    rec.protocol = formatProtocol(rdata->tp_info.transport);

    fillCommonFields(rec, rdata->msg_info.msg, false);
    emitRecord(rec);
}

void handleTx(pjsip_tx_data* tdata) {
    if (!tdata) {
        return;
    }

    SipPacketRecord rec;
    if (tdata->buf.start && tdata->buf.cur > tdata->buf.start) {
        const auto len = static_cast<int>(tdata->buf.cur - tdata->buf.start);
        rec.rawMessage = QString::fromUtf8(tdata->buf.start, len);
    } else if (tdata->msg) {
        char printBuf[PJSIP_MAX_PKT_LEN];
        const int len = pjsip_msg_print(tdata->msg, printBuf, sizeof(printBuf) - 1);
        if (len > 0) {
            printBuf[len] = '\0';
            rec.rawMessage = QString::fromUtf8(printBuf, len);
        }
    }

    rec.srcAddr = formatTransportLocalAddr(tdata->tp_info.transport);
    if (tdata->tp_info.dst_name[0] != '\0') {
        rec.dstAddr = QStringLiteral("%1:%2")
                          .arg(QString::fromUtf8(tdata->tp_info.dst_name))
                          .arg(tdata->tp_info.dst_port);
    } else if (pj_sockaddr_has_addr(&tdata->tp_info.dst_addr)) {
        char addrBuf[PJ_INET6_ADDRSTRLEN + 16];
        pj_bzero(addrBuf, sizeof(addrBuf));
        pj_sockaddr_print(&tdata->tp_info.dst_addr, addrBuf, sizeof(addrBuf), 3);
        rec.dstAddr = QString::fromUtf8(addrBuf);
    } else {
        rec.dstAddr = QStringLiteral("remote");
    }
    rec.protocol = formatProtocol(tdata->tp_info.transport);

    fillCommonFields(rec, tdata->msg, true);
    emitRecord(rec);
}

pj_bool_t onRxRequest(pjsip_rx_data* rdata) {
    handleRx(rdata);
    return PJ_FALSE;
}

pj_bool_t onRxResponse(pjsip_rx_data* rdata) {
    handleRx(rdata);
    return PJ_FALSE;
}

pj_status_t onTxRequest(pjsip_tx_data* tdata) {
    handleTx(tdata);
    return PJ_SUCCESS;
}

pj_status_t onTxResponse(pjsip_tx_data* tdata) {
    handleTx(tdata);
    return PJ_SUCCESS;
}

pjsip_module mod_bupt_sniffer = {
    nullptr,
    nullptr,
    {const_cast<char*>("mod-bupt-sniffer"), 16},
    -1,
    PJSIP_MOD_PRIORITY_TRANSPORT_LAYER - 1,
    nullptr,  // load
    nullptr,  // start
    nullptr,  // stop
    nullptr,  // unload
    &onRxRequest,
    &onRxResponse,
    &onTxRequest,
    &onTxResponse,
    nullptr   // on_tsx_state
};

}  // namespace

SipPacketSniffer::~SipPacketSniffer() {
    unregisterModule();
}

bool SipPacketSniffer::registerModule(PacketCallback callback) {
    unregisterModule();

    pjsip_endpoint* endpt = pjsua_get_pjsip_endpt();
    if (!endpt) {
        return false;
    }

    {
        std::lock_guard<std::mutex> lock(g_snifferMutex);
        g_packetCallback = std::move(callback);
    }

    mod_bupt_sniffer.id = -1;
    const pj_status_t status = pjsip_endpt_register_module(endpt, &mod_bupt_sniffer);
    if (status != PJ_SUCCESS) {
        std::lock_guard<std::mutex> lock(g_snifferMutex);
        g_packetCallback = nullptr;
        return false;
    }

    m_registered = true;
    return true;
}

void SipPacketSniffer::unregisterModule() {
    {
        std::lock_guard<std::mutex> lock(g_snifferMutex);
        g_packetCallback = nullptr;
    }

    if (!m_registered) {
        return;
    }

    pjsip_endpoint* endpt = pjsua_get_pjsip_endpt();
    if (endpt && mod_bupt_sniffer.id >= 0) {
        pjsip_endpt_unregister_module(endpt, &mod_bupt_sniffer);
    }
    mod_bupt_sniffer.id = -1;
    m_registered = false;
}

bool SipPacketSniffer::isRegistered() const {
    return m_registered;
}

void SipPacketSniffer::resetCounter() {
    g_packetCounter.store(0, std::memory_order_relaxed);
}

}  // namespace bupt
