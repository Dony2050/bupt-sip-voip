#include "SipCapture.h"
#include "SipTrace.h"

#include <QDateTime>
#include <QFile>
#include <QHostAddress>
#include <QMap>
#include <QLibrary>
#include <QNetworkInterface>
#include <QSaveFile>
#include <QtEndian>

#ifdef Q_OS_WIN
#include <winsock2.h>
#include <windows.h>
#include <iphlpapi.h>
#include <QUuid>
#else
#include <sys/time.h>
#endif

namespace bupt {
namespace {
constexpr int maxFrames = 4096;
constexpr int maxBytes = 8 * 1024 * 1024;
constexpr int upperPdu = 252;  // LINKTYPE_WIRESHARK_UPPER_PDU, never a network frame

QNetworkInterface interfaceFor(const SipEndpoint& target) {
    for (const auto& iface : QNetworkInterface::allInterfaces()) {
        if (!iface.flags().testFlag(QNetworkInterface::IsUp)) continue;
        if (target.loopback() && iface.flags().testFlag(QNetworkInterface::IsLoopBack)) return iface;
        if (!target.loopback())
            for (const auto& e : iface.addressEntries())
                if (e.ip() == QHostAddress(target.ip)) return iface;
    }
    return {};
}

QByteArray deviceName(const SipEndpoint& target) {
    const auto iface = interfaceFor(target);
    if (!iface.isValid()) return {};
#ifdef Q_OS_WIN
    if (target.loopback()) return "\\Device\\NPF_Loopback";
    NET_LUID luid{};
    GUID guid{};
    if (ConvertInterfaceIndexToLuid(iface.index(), &luid) || ConvertInterfaceLuidToGuid(&luid, &guid)) return {};
    return "\\Device\\NPF_" + QUuid(guid).toString().toUpper().toLatin1();
#else
    return iface.name().toUtf8();
#endif
}

QByteArray le32(quint32 x) {
    x = qToLittleEndian(x);
    return QByteArray(reinterpret_cast<const char*>(&x), 4);
}
QByteArray le16(quint16 x) {
    x = qToLittleEndian(x);
    return QByteArray(reinterpret_cast<const char*>(&x), 2);
}
QByteArray padded(QByteArray s) {
    return s.append(QByteArray((4 - s.size() % 4) % 4, '\0'));
}
QByteArray option(int code, const QByteArray& text) {
    return le16(code) + le16(text.size()) + padded(text);
}
QByteArray block(int type, const QByteArray& body) {
    const auto length = le32(body.size() + 12);
    return le32(type) + length + body + length;
}
QByteArray header(int link, const QString& name) {
    // One little-endian pcapng section and one interface. Default tsresol is µs.
    return block(0x0a0d0d0a, le32(0x1a2b3c4d) + le16(1) + le16(0) + QByteArray(8, '\xff')) +
           block(1, le16(link) + le16(0) + le32(262144) + option(2, name.toUtf8()) + le32(0));
}

// Wireshark Exported PDU with dissector name "sip". No invented IP/UDP headers.
// Redaction changes the body length, so remeasure just this exported copy.
QByteArray redactedPdu(const QString& text) {
    auto lines = text.section("\n\n", 0, 0).split('\n');
    const auto body = text.section("\n\n", 1).replace("\n", "\r\n").toUtf8();
    for (auto& line : lines) {
        const auto key = line.section(':', 0, 0).trimmed().toLower();
        if (key == "content-length" || key == "l")
            line = QStringLiteral("Content-Length: %1").arg(body.size());
    }
    return QByteArray("\x00\x0c\x00\x04sip\0\0\0\0\0", 12) + lines.join("\r\n").toUtf8() + "\r\n\r\n" + body;
}

int ipOffset(int link) {
    switch (link) {
    case 0: case 108: return 4;
    case 1: return 14;
    case 12: return 0;
    case 113: return 16;
    case 276: return 20;
    default: return -1;
    }
}

QString driverHelp() {
#ifdef Q_OS_WIN
    return QStringLiteral("请安装或检查 Npcap，允许当前用户抓包。");
#elif defined(Q_OS_MACOS)
    return QStringLiteral("请安装 Wireshark 附带的 ChmodBPF 并确认抓包权限。");
#else
    return QStringLiteral("请检查 libpcap 和网卡读取权限。");
#endif
}
}  // namespace

bool SipEndpoint::ready() const {
    return QHostAddress(ip).toIPv4Address() != 0 && port > 0 && port <= 65535;
}
bool SipEndpoint::loopback() const {
    return QHostAddress(ip).isLoopback() || (!direct && !ip.isEmpty() && QHostAddress(ip) == QHostAddress(server));
}
QString SipEndpoint::interfaceName() const {
    const auto iface = interfaceFor(*this);
    if (!iface.isValid()) return QStringLiteral("网卡不可用");
#ifdef Q_OS_WIN
    return loopback() ? QStringLiteral("本机回环 · Npcap") : iface.humanReadableName();
#else
    return loopback() ? QStringLiteral("本机回环 · %1").arg(iface.name()) : iface.name();
#endif
}
QString SipEndpoint::filter() const {
    if (!ready()) return {};
    const auto host = QHostAddress(ip).toString();
    QString src = QStringLiteral("src host %1 and src port %2").arg(host).arg(port);
    QString dst = QStringLiteral("dst host %1 and dst port %2").arg(host).arg(port);
    // The OS assigns an ephemeral source port to outgoing TCP connections.
    const auto remote = QHostAddress(server);
    if (tcp && remote.toIPv4Address() && serverPort > 0 && serverPort <= 65535) {
        src += QStringLiteral(" or (src host %1 and dst host %2 and dst port %3)")
                   .arg(host, remote.toString()).arg(serverPort);
        dst += QStringLiteral(" or (dst host %1 and src host %2 and src port %3)")
                   .arg(host, remote.toString()).arg(serverPort);
    }
    const auto socket = QStringLiteral("((%1) or (%2))").arg(src, dst);
    if (tcp) return "ip and tcp and " + socket;
    // Non-initial IP fragments have no UDP header. They are accepted only
    // for a pending SIP datagram that already passed the port/first-line check.
    return QStringLiteral("ip and udp and (%1 or (host %2 and (ip[6:2] & 0x1fff != 0)))")
        .arg(socket, host);
}

// Resolve only the stable libpcap/Npcap C ABI at run time. No driver is
// bundled, installed or elevated by the phone. Win32 timeval is two LONGs.
struct SipCapture::Device {
    struct PacketHeader { timeval stamp; quint32 captured, original; };
    struct Filter { unsigned int length; void* instructions; };
    struct Datagram {
        QByteArray first, payload;
        QList<QPair<qint64, QByteArray>> frames;
        int expected = 0;
    };
    QMap<QByteArray, Datagram> pending;
    using Handle = void*;
    Handle (*create)(const char*, char*) = nullptr;
    int (*setSnapLen)(Handle, int) = nullptr;
    int (*setImmediate)(Handle, int) = nullptr;
    int (*setTimeout)(Handle, int) = nullptr;
    int (*activate)(Handle) = nullptr;
    void (*close)(Handle) = nullptr;
    int (*compile)(Handle, Filter*, const char*, int, quint32) = nullptr;
    int (*setFilter)(Handle, Filter*) = nullptr;
    void (*freeCode)(Filter*) = nullptr;
    int (*nonblock)(Handle, int, char*) = nullptr;
    int (*datalink)(Handle) = nullptr;
    int (*next)(Handle, PacketHeader**, const unsigned char**) = nullptr;
    Handle handle = nullptr;
    int link = -1;
#ifdef Q_OS_WIN
    HMODULE library = nullptr;
    auto symbol(const char* name) { return GetProcAddress(library, name); }
#else
    QLibrary library;
    auto symbol(const char* name) { return library.resolve(name); }
#endif
    ~Device() {
        if (handle) close(handle);
#ifdef Q_OS_WIN
        if (library) FreeLibrary(library);
#endif
    }
    bool open(const SipEndpoint& target) {
        const auto name = deviceName(target);
        const auto filter = target.filter().toLatin1();
        if (name.isEmpty() || filter.isEmpty()) return false;
#ifdef Q_OS_WIN
        wchar_t system[MAX_PATH];
        const auto size = GetSystemDirectoryW(system, MAX_PATH);
        if (!size || size >= MAX_PATH) return false;
        const auto dll = QString::fromWCharArray(system) + "\\Npcap\\wpcap.dll";
        library = LoadLibraryExW(reinterpret_cast<LPCWSTR>(dll.utf16()), nullptr,
                                 LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
        if (!library) return false;
#elif defined(Q_OS_MACOS)
        library.setFileName("/usr/lib/libpcap.A.dylib");
#else
        library.setFileName("libpcap.so.0.8");
#endif
#define PCAP_BIND(member, function) \
        member = reinterpret_cast<decltype(member)>(symbol("pcap_" #function)); \
        if (!member) return false
        PCAP_BIND(create, create);
        PCAP_BIND(setSnapLen, set_snaplen);
        PCAP_BIND(setImmediate, set_immediate_mode);
        PCAP_BIND(setTimeout, set_timeout);
        PCAP_BIND(activate, activate);
        PCAP_BIND(close, close);
        PCAP_BIND(compile, compile);
        PCAP_BIND(setFilter, setfilter);
        PCAP_BIND(freeCode, freecode);
        PCAP_BIND(nonblock, setnonblock);
        PCAP_BIND(datalink, datalink);
        PCAP_BIND(next, next_ex);
#undef PCAP_BIND
        char error[256]{};
        handle = create(name.constData(), error);
        if (!handle || setSnapLen(handle, 262144) || setTimeout(handle, 40) ||
            setImmediate(handle, 1) || activate(handle) < 0) return false;
        link = datalink(handle);
        if (ipOffset(link) < 0) return false;
        return apply(filter) && nonblock(handle, 1, error) == 0;
    }
    bool apply(const QByteArray& filter) {
        Filter code{};
        if (compile(handle, &code, filter.constData(), 1, 0xffffffff) < 0) return false;
        const int result = setFilter(handle, &code);
        freeCode(&code);
        return result == 0;
    }
};

SipCapture::SipCapture() = default;
SipCapture::~SipCapture() = default;

void SipCapture::start(const SipEndpoint& endpoint) {
    if (!endpoint.ready() || active_) return;
    started_ = QDateTime::currentMSecsSinceEpoch();
    endpoint_ = endpoint;
    frames_ = 0;
    packets_.clear();
    notice_.clear();
    device_ = std::make_unique<Device>();
    network_ = device_->open(endpoint);
    if (!network_) {
        device_.reset();
        notice_ = QStringLiteral("未能打开网卡。%1 当前只记录脱敏 SIP 副本。").arg(driverHelp());
        data_ = header(upperPdu, "BUPT SIP - redacted application PDUs (no network frames)");
    } else {
        // On BSD the DLT_RAW value 12 maps to savefile LINKTYPE_RAW 101.
        data_ = header(device_->link == 12 ? 101 : device_->link, endpoint.interfaceName());
    }
    active_ = true;
}

SipPacketRecord SipCapture::decodeUdp(const QByteArray& frame, int link, const SipEndpoint& local) {
    const int offset = ipOffset(link);
    if (offset < 0 || frame.size() < offset + 28) return {};
    const auto* ip = reinterpret_cast<const uchar*>(frame.constData()) + offset;
    const int ihl = (ip[0] & 15) * 4;
    const int size = qFromBigEndian<quint16>(ip + 2);
    if (ip[0] >> 4 != 4 || ip[9] != 17 || ihl < 20 || size < ihl + 8 || offset + size > frame.size() ||
        (qFromBigEndian<quint16>(ip + 6) & 0x3fff)) return {};
    const auto* udp = ip + ihl;
    const int length = qFromBigEndian<quint16>(udp + 4);
    if (length <= 8 || length > size - ihl) return {};
    const auto src = QHostAddress(qFromBigEndian<quint32>(ip + 12)).toString();
    const auto dst = QHostAddress(qFromBigEndian<quint32>(ip + 16)).toString();
    const int sport = qFromBigEndian<quint16>(udp);
    const int dport = qFromBigEndian<quint16>(udp + 2);
    SipPacketRecord p;
    p.outgoing = src == local.ip && sport == local.port;
    if (!p.outgoing && !(dst == local.ip && dport == local.port)) return {};
    p.rawMessage = QString::fromUtf8(reinterpret_cast<const char*>(udp + 8), length - 8);
    const auto first = p.rawMessage.section('\n', 0, 0).trimmed();
    if (!first.startsWith("SIP/2.0 ") && !first.endsWith(" SIP/2.0")) return {};
    p.srcAddr = src + ":" + QString::number(sport);
    p.dstAddr = dst + ":" + QString::number(dport);
    p.protocol = "UDP";
    describeSignal(p);
    p.methodOrStatus = p.response ? first.mid(8).left(60) : first.section(' ', 0, 0).left(24);
    if (p.cseq.isEmpty() || p.callId.isEmpty()) return {};
    return p;
}

void SipCapture::beforeDial(const QString& uri) {
    if (!device_ || !endpoint_.tcp || !endpoint_.direct) return;
    auto target = cleanSipUri(uri).section('@', -1);
    if (target.startsWith("sip:", Qt::CaseInsensitive)) target.remove(0, 4);
    endpoint_.server = target.section(':', 0, 0);
    endpoint_.serverPort = target.contains(':') ? target.section(':', 1, 1).toInt() : 5060;
    poll();
    if (device_ && (!QHostAddress(endpoint_.server).toIPv4Address() ||
                    !device_->apply(endpoint_.filter().toLatin1())))
        notice_ = QStringLiteral("无法确认 TCP 对端地址，仅抓取本机监听端口的流量。");
}

void SipCapture::consumeUdp(const QByteArray& bytes, qint64 us) {
    const int offset = ipOffset(device_->link);
    if (offset < 0 || bytes.size() < offset + 20) return;
    const auto* ip = reinterpret_cast<const uchar*>(bytes.constData()) + offset;
    const int flags = qFromBigEndian<quint16>(ip + 6);
    if ((flags & 0x3fff) == 0) {
        auto row = decodeUdp(bytes, device_->link, endpoint_);
        if (row.methodOrStatus.isEmpty()) return;
        row.id = frames_ + 1;
        row.timestamp = QDateTime::fromMSecsSinceEpoch(us / 1000).toString("HH:mm:ss.zzz");
        row.monotonicMs = us / 1000;
        packets_.append(row);
        frame(bytes, us);
        return;
    }
    // A video INVITE with SDP often exceeds a 1500-byte MTU. Reassemble only
    // for display, preserve the original fragment bytes and timestamps on disk.
    const int ihl = (ip[0] & 15) * 4;
    const int size = qFromBigEndian<quint16>(ip + 2);
    if (ihl < 20 || size <= ihl || size + offset > bytes.size() || ip[9] != 17) return;
    const int pos = (flags & 0x1fff) * 8;
    const auto key = bytes.mid(offset+12, 8) + bytes.mid(offset+4, 2);
    auto& pending = device_->pending;
    if (!pos) {
        if (size < ihl + 16 || !bytes.mid(offset + ihl + 8, size - ihl - 8).split('\n').first().contains("SIP/2.0")) return;
        const int expected = qFromBigEndian<quint16>(ip + ihl + 4);
        if (expected + ihl > 65535 || expected <= size - ihl) return;
        if (pending.size() >= 8) pending.erase(pending.begin());
        auto& start = pending[key];
        start = {};
        start.expected = expected;
        start.first = bytes.left(offset + ihl);
    }
    auto it = pending.find(key);
    if (it == pending.end()) return;
    auto& d = it.value();
    if (pos != d.payload.size() || pos + size - ihl > d.expected || d.frames.size() >= 64 ||
        (!d.frames.isEmpty() && us - d.frames.first().first > 2000000)) {
        pending.erase(it);
        return;
    }
    d.payload += bytes.mid(offset + ihl, size - ihl);
    d.frames.append({us, bytes});
    if (flags & 0x2000) return;
    auto complete = std::move(d);
    pending.erase(it);
    if (complete.payload.size() != complete.expected) return;
    auto* hdr = reinterpret_cast<uchar*>(complete.first.data()) + offset;
    qToBigEndian<quint16>(complete.first.size() - offset + complete.expected, hdr + 2);
    qToBigEndian<quint16>(0, hdr + 6);
    auto row = decodeUdp(complete.first + complete.payload, device_->link, endpoint_);
    if (row.methodOrStatus.isEmpty()) return;
    if (frames_ + complete.frames.size() > maxFrames || data_.size() + complete.expected + 16384 > maxBytes) {
        finish(QStringLiteral("已达记录上限，请先导出。"));
        return;
    }
    row.id = frames_ + complete.frames.size();
    row.timestamp = QDateTime::fromMSecsSinceEpoch(us / 1000).toString("HH:mm:ss.zzz");
    row.monotonicMs = us / 1000;
    packets_.append(row);
    for (const auto& part : complete.frames) frame(part.second, part.first);
}

void SipCapture::poll() {
    if (!device_) return;
    for (int i = 0; i < 128 && active_; ++i) {
        Device::PacketHeader* h = nullptr;
        const unsigned char* b = nullptr;
        const auto n = device_->next(device_->handle, &h, &b);
        if (n == 0) break;
        if (n < 0) {
            finish(QStringLiteral("网卡读取中断。可导出已收到的帧，检查连接后重新开始。"));
            return;
        }
        if (!h || !b || h->captured != h->original || h->captured > 262144) continue;
        const auto us = qint64(h->stamp.tv_sec) * 1000000 + h->stamp.tv_usec;
        if (us / 1000 < started_) continue;
        const QByteArray bytes(reinterpret_cast<const char*>(b), h->captured);
        if (endpoint_.tcp) frame(bytes, us);
        else consumeUdp(bytes, us);
    }
}

void SipCapture::appendSignal(SipPacketRecord row) {
    // For TCP, only the SIP stack knows the message boundaries after reassembly.
    if (!active_ || (network_ && !endpoint_.tcp) || row.rawMessage.isEmpty() ||
        (row.epochMs && row.epochMs < started_)) return;
    row.id = packets_.size() + 1;
    packets_.append(row);
    if (!network_) {
        frame(redactedPdu(row.rawMessage), row.epochMs * 1000,
              (row.outgoing ? QStringLiteral("发出") : QStringLiteral("收到")) +
              QStringLiteral(" · 脱敏应用层副本，无网络帧"));
    } else if (packets_.size() >= maxFrames) {
        finish(QStringLiteral("已达记录上限，请先导出。"));
    }
}

void SipCapture::frame(const QByteArray& bytes, qint64 us, const QString& comment) {
    QByteArray body = le32(0) + le32(us >> 32) + le32(us) + le32(bytes.size()) + le32(bytes.size()) + padded(bytes);
    if (!comment.isEmpty()) body += option(1, comment.toUtf8()) + le32(0);
    data_ += block(6, body);
    if (++frames_ >= maxFrames || data_.size() >= maxBytes)
        finish(QStringLiteral("已达记录上限，已自动停止。请先导出。"));
}
void SipCapture::finish(const QString& reason) {
    device_.reset();
    active_ = false;
    if (!reason.isEmpty()) notice_ = reason;
}
void SipCapture::stop() {
    poll();
    finish({});
}
bool SipCapture::save(const QString& path) const {
    if (!frames_ || active_ || path.isEmpty()) return false;
    QSaveFile out(path);
    if (!out.open(QIODevice::WriteOnly)) return false;
#ifndef Q_OS_WIN
    if (!out.setPermissions(QFile::ReadOwner | QFile::WriteOwner)) return false;
#endif
    return out.write(data_) == data_.size() && out.commit();
}
}  // namespace bupt
