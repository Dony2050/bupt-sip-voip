#include "VideoFrameSink.h"

#include <QDateTime>
#include <QRgb>

#include <pjmedia-videodev/videodev_imp.h>

#include <algorithm>
#include <cstdint>
#include <cstring>

namespace bupt {

namespace {

constexpr const char* kQtSinkDriverName = "QtSink";
constexpr const char* kQtSinkDeviceName = "QtSink Renderer";
constexpr unsigned kDefaultWidth = 640;
constexpr unsigned kDefaultHeight = 480;
constexpr unsigned kDefaultFps = 25;

static const pjmedia_format_id kSupportedFmts[] = {
    PJMEDIA_FORMAT_I420,
    PJMEDIA_FORMAT_YV12,
    PJMEDIA_FORMAT_NV12,
    PJMEDIA_FORMAT_YUY2,
    PJMEDIA_FORMAT_UYVY,
    PJMEDIA_FORMAT_RGB24,
    PJMEDIA_FORMAT_RGBA,
    PJMEDIA_FORMAT_BGRA,
};

struct QtNullRenderFactory {
    pjmedia_vid_dev_factory base;
    pj_pool_t* pool;
    pj_pool_factory* pf;
    pjmedia_vid_dev_info devInfo;
};

struct QtNullRenderStream {
    pjmedia_vid_dev_stream base;
    pjmedia_vid_dev_param param;
    pj_pool_t* pool;
    pj_bool_t hidden;
    pjmedia_rect_size windowSize;
    pjmedia_coord windowPos;
};

static pj_status_t qtNullStreamGetParam(pjmedia_vid_dev_stream* s, pjmedia_vid_dev_param* pi) {
    auto* strm = reinterpret_cast<QtNullRenderStream*>(s);
    if (!strm || !pi) {
        return PJ_EINVAL;
    }
    pj_memcpy(pi, &strm->param, sizeof(*pi));
    return PJ_SUCCESS;
}

static pj_status_t qtNullStreamGetCap(pjmedia_vid_dev_stream* s, pjmedia_vid_dev_cap cap, void* value) {
    auto* strm = reinterpret_cast<QtNullRenderStream*>(s);
    if (!strm || !value) {
        return PJ_EINVAL;
    }
    switch (cap) {
        case PJMEDIA_VID_DEV_CAP_FORMAT:
            pj_memcpy(value, &strm->param.fmt, sizeof(strm->param.fmt));
            return PJ_SUCCESS;
        case PJMEDIA_VID_DEV_CAP_OUTPUT_HIDE:
            *static_cast<pj_bool_t*>(value) = strm->hidden;
            return PJ_SUCCESS;
        case PJMEDIA_VID_DEV_CAP_OUTPUT_RESIZE:
            *static_cast<pjmedia_rect_size*>(value) = strm->windowSize;
            return PJ_SUCCESS;
        case PJMEDIA_VID_DEV_CAP_OUTPUT_POSITION:
            *static_cast<pjmedia_coord*>(value) = strm->windowPos;
            return PJ_SUCCESS;
        case PJMEDIA_VID_DEV_CAP_OUTPUT_WINDOW_FLAGS:
            *static_cast<unsigned*>(value) = strm->param.window_flags;
            return PJ_SUCCESS;
        default:
            return PJMEDIA_EVID_INVCAP;
    }
}

static pj_status_t qtNullStreamSetCap(pjmedia_vid_dev_stream* s, pjmedia_vid_dev_cap cap, const void* value) {
    auto* strm = reinterpret_cast<QtNullRenderStream*>(s);
    if (!strm || !value) {
        return PJ_EINVAL;
    }
    switch (cap) {
        case PJMEDIA_VID_DEV_CAP_FORMAT: {
            const auto* fmt = static_cast<const pjmedia_format*>(value);
            pj_memcpy(&strm->param.fmt, fmt, sizeof(strm->param.fmt));
            const auto* vfd = pjmedia_format_get_video_format_detail(&strm->param.fmt, PJ_TRUE);
            if (vfd) {
                strm->windowSize = vfd->size;
            }
            return PJ_SUCCESS;
        }
        case PJMEDIA_VID_DEV_CAP_OUTPUT_HIDE:
            strm->hidden = *static_cast<const pj_bool_t*>(value);
            return PJ_SUCCESS;
        case PJMEDIA_VID_DEV_CAP_OUTPUT_RESIZE:
            strm->windowSize = *static_cast<const pjmedia_rect_size*>(value);
            return PJ_SUCCESS;
        case PJMEDIA_VID_DEV_CAP_OUTPUT_POSITION:
            strm->windowPos = *static_cast<const pjmedia_coord*>(value);
            return PJ_SUCCESS;
        case PJMEDIA_VID_DEV_CAP_OUTPUT_WINDOW_FLAGS:
            strm->param.window_flags = *static_cast<const unsigned*>(value);
            return PJ_SUCCESS;
        default:
            return PJ_SUCCESS;
    }
}

static pj_status_t qtNullStreamStart(pjmedia_vid_dev_stream* /*s*/) {
    return PJ_SUCCESS;
}

static pj_status_t qtNullStreamGetFrame(pjmedia_vid_dev_stream* /*s*/, pjmedia_frame* /*frame*/) {
    return PJ_EINVALIDOP;
}

static pj_status_t qtNullStreamPutFrame(pjmedia_vid_dev_stream* /*s*/, const pjmedia_frame* /*frame*/) {
    // Headless renderer: real frame extraction happens cleanly via VideoFrameSink on vid_conf.
    return PJ_SUCCESS;
}

static pj_status_t qtNullStreamStop(pjmedia_vid_dev_stream* /*s*/) {
    return PJ_SUCCESS;
}

static pj_status_t qtNullStreamDestroy(pjmedia_vid_dev_stream* s) {
    auto* strm = reinterpret_cast<QtNullRenderStream*>(s);
    if (!strm) {
        return PJ_EINVAL;
    }
    pj_pool_release(strm->pool);
    return PJ_SUCCESS;
}

static pjmedia_vid_dev_stream_op g_qtNullStreamOp = {
    &qtNullStreamGetParam,
    &qtNullStreamGetCap,
    &qtNullStreamSetCap,
    &qtNullStreamStart,
    &qtNullStreamGetFrame,
    &qtNullStreamPutFrame,
    &qtNullStreamStop,
    &qtNullStreamDestroy
};

static pj_status_t qtNullFactoryInit(pjmedia_vid_dev_factory* f) {
    auto* qf = reinterpret_cast<QtNullRenderFactory*>(f);
    pj_bzero(&qf->devInfo, sizeof(qf->devInfo));
    pj_ansi_strxcpy(qf->devInfo.name, kQtSinkDeviceName, sizeof(qf->devInfo.name));
    pj_ansi_strxcpy(qf->devInfo.driver, kQtSinkDriverName, sizeof(qf->devInfo.driver));
    qf->devInfo.dir = PJMEDIA_DIR_RENDER;
    qf->devInfo.has_callback = PJ_FALSE;
    qf->devInfo.caps = PJMEDIA_VID_DEV_CAP_FORMAT |
                       PJMEDIA_VID_DEV_CAP_OUTPUT_HIDE |
                       PJMEDIA_VID_DEV_CAP_OUTPUT_RESIZE |
                       PJMEDIA_VID_DEV_CAP_OUTPUT_POSITION |
                       PJMEDIA_VID_DEV_CAP_OUTPUT_WINDOW_FLAGS;
    qf->devInfo.fmt_cnt = PJ_ARRAY_SIZE(kSupportedFmts);
    for (unsigned i = 0; i < qf->devInfo.fmt_cnt; ++i) {
        pjmedia_format_init_video(&qf->devInfo.fmt[i],
                                  kSupportedFmts[i],
                                  kDefaultWidth,
                                  kDefaultHeight,
                                  kDefaultFps,
                                  1);
    }
    return PJ_SUCCESS;
}

static pj_status_t qtNullFactoryDestroy(pjmedia_vid_dev_factory* f) {
    auto* qf = reinterpret_cast<QtNullRenderFactory*>(f);
    if (qf && qf->pool) {
        pj_pool_t* p = qf->pool;
        qf->pool = nullptr;
        pj_pool_release(p);
    }
    return PJ_SUCCESS;
}

static unsigned qtNullFactoryGetDevCount(pjmedia_vid_dev_factory* /*f*/) {
    return 1;
}

static pj_status_t qtNullFactoryGetDevInfo(pjmedia_vid_dev_factory* f,
                                           unsigned index,
                                           pjmedia_vid_dev_info* info) {
    auto* qf = reinterpret_cast<QtNullRenderFactory*>(f);
    if (!qf || !info || index >= 1) {
        return PJMEDIA_EVID_INVDEV;
    }
    pj_memcpy(info, &qf->devInfo, sizeof(*info));
    return PJ_SUCCESS;
}

static pj_status_t qtNullFactoryDefaultParam(pj_pool_t* /*pool*/,
                                             pjmedia_vid_dev_factory* f,
                                             unsigned index,
                                             pjmedia_vid_dev_param* param) {
    auto* qf = reinterpret_cast<QtNullRenderFactory*>(f);
    if (!qf || !param || index >= 1) {
        return PJMEDIA_EVID_INVDEV;
    }
    pj_bzero(param, sizeof(*param));
    param->dir = PJMEDIA_DIR_RENDER;
    param->cap_id = PJMEDIA_VID_INVALID_DEV;
    param->rend_id = static_cast<pjmedia_vid_dev_index>(index);
    param->clock_rate = 90000;
    param->flags = PJMEDIA_VID_DEV_CAP_FORMAT;
    pj_memcpy(&param->fmt, &qf->devInfo.fmt[0], sizeof(param->fmt));
    return PJ_SUCCESS;
}

static pj_status_t qtNullFactoryCreateStream(pjmedia_vid_dev_factory* f,
                                             pjmedia_vid_dev_param* param,
                                             const pjmedia_vid_dev_cb* /*cb*/,
                                             void* /*user_data*/,
                                             pjmedia_vid_dev_stream** p_vid_strm) {
    auto* qf = reinterpret_cast<QtNullRenderFactory*>(f);
    if (!qf || !param || !p_vid_strm || param->dir != PJMEDIA_DIR_RENDER) {
        return PJ_EINVAL;
    }

    pj_pool_t* pool = pj_pool_create(qf->pf, "qtsink-rend", 512, 512, nullptr);
    if (!pool) {
        return PJ_ENOMEM;
    }

    auto* strm = PJ_POOL_ZALLOC_T(pool, QtNullRenderStream);
    strm->pool = pool;
    pj_memcpy(&strm->param, param, sizeof(*param));
    strm->hidden = PJ_TRUE;
    const auto* vfd = pjmedia_format_get_video_format_detail(&param->fmt, PJ_TRUE);
    if (vfd) {
        strm->windowSize = vfd->size;
    } else {
        strm->windowSize.w = kDefaultWidth;
        strm->windowSize.h = kDefaultHeight;
    }
    strm->base.op = &g_qtNullStreamOp;

    *p_vid_strm = &strm->base;
    return PJ_SUCCESS;
}

static pj_status_t qtNullFactoryRefresh(pjmedia_vid_dev_factory* /*f*/) {
    return PJ_SUCCESS;
}

static pjmedia_vid_dev_factory_op g_qtNullFactoryOp = {
    &qtNullFactoryInit,
    &qtNullFactoryDestroy,
    &qtNullFactoryGetDevCount,
    &qtNullFactoryGetDevInfo,
    &qtNullFactoryDefaultParam,
    &qtNullFactoryCreateStream,
    &qtNullFactoryRefresh
};

static pjmedia_vid_dev_factory* createQtNullFactory(pj_pool_factory* pf) {
    pj_pool_t* pool = pj_pool_create(pf, "qtsink-factory", 512, 512, nullptr);
    if (!pool) {
        return nullptr;
    }
    auto* f = PJ_POOL_ZALLOC_T(pool, QtNullRenderFactory);
    f->pf = pf;
    f->pool = pool;
    f->base.op = &g_qtNullFactoryOp;
    return &f->base;
}

std::mutex g_factoryRegMutex;
bool g_factoryRegistered = false;

pjmedia_vid_dev_index findQtSinkDeviceIndex() {
    const unsigned count = pjsua_vid_dev_count();
    for (unsigned i = 0; i < count; ++i) {
        pjmedia_vid_dev_info info;
        if (pjsua_vid_dev_get_info(static_cast<pjmedia_vid_dev_index>(i), &info) == PJ_SUCCESS) {
            if ((info.dir & PJMEDIA_DIR_RENDER) &&
                std::strcmp(info.driver, kQtSinkDriverName) == 0) {
                return static_cast<pjmedia_vid_dev_index>(i);
            }
        }
    }
    return PJMEDIA_VID_INVALID_DEV;
}

inline int clampByte(int v) {
    return v < 0 ? 0 : (v > 255 ? 255 : v);
}

inline QRgb yuvToRgb(int yVal, int uVal, int vVal) {
    const int c = yVal - 16;
    const int d = uVal - 128;
    const int e = vVal - 128;
    const int r = clampByte((298 * c + 409 * e + 128) >> 8);
    const int g = clampByte((298 * c - 100 * d - 208 * e + 128) >> 8);
    const int b = clampByte((298 * c + 516 * d + 128) >> 8);
    return qRgb(r, g, b);
}

}  // namespace

pjmedia_vid_dev_index ensureQtNullRendererRegistered() {
    std::lock_guard<std::mutex> lock(g_factoryRegMutex);
    pjmedia_vid_dev_index existing = findQtSinkDeviceIndex();
    if (existing != PJMEDIA_VID_INVALID_DEV) {
        g_factoryRegistered = true;
        return existing;
    }

    const pj_status_t status = pjmedia_vid_register_factory(&createQtNullFactory, nullptr);
    if (status != PJ_SUCCESS) {
        return PJMEDIA_VID_INVALID_DEV;
    }
    g_factoryRegistered = true;
    return findQtSinkDeviceIndex();
}

void unregisterQtNullRenderer() {
    std::lock_guard<std::mutex> lock(g_factoryRegMutex);
    if (!g_factoryRegistered) {
        return;
    }
    pjmedia_vid_unregister_factory(&createQtNullFactory, nullptr);
    g_factoryRegistered = false;
}

VideoFrameSink::~VideoFrameSink() {
    detach();
}

bool VideoFrameSink::isNativelySupportedFormat(pj_uint32_t fmtId) {
    for (pjmedia_format_id supported : kSupportedFmts) {
        if (static_cast<pj_uint32_t>(supported) == fmtId) {
            return true;
        }
    }
    return false;
}

bool VideoFrameSink::attachToConfSlot(pjsua_conf_port_id srcSlot,
                                      const QString& portName,
                                      FrameCallback callback) {
    if (srcSlot == PJSUA_INVALID_ID) {
        return false;
    }

    detach();

    pjsua_vid_conf_port_info srcInfo;
    pj_bzero(&srcInfo, sizeof(srcInfo));
    if (pjsua_vid_conf_get_port_info(srcSlot, &srcInfo) != PJ_SUCCESS) {
        return false;
    }

    pjmedia_format sinkFmt = srcInfo.format;
    const auto* vfd = pjmedia_format_get_video_format_detail(&sinkFmt, PJ_TRUE);
    if (!vfd || vfd->size.w == 0 || vfd->size.h == 0) {
        pjmedia_format_init_video(&sinkFmt, PJMEDIA_FORMAT_I420, kDefaultWidth, kDefaultHeight, 15, 1);
    } else if (!isNativelySupportedFormat(sinkFmt.id)) {
        const unsigned fpsNum = vfd->fps.num > 0 ? vfd->fps.num : 15;
        const unsigned fpsDenum = vfd->fps.denum > 0 ? vfd->fps.denum : 1;
        pjmedia_format_init_video(&sinkFmt, PJMEDIA_FORMAT_I420, vfd->size.w, vfd->size.h, fpsNum, fpsDenum);
    }

    auto state = std::make_shared<PortState>();
    const QByteArray nameUtf8 = portName.isEmpty() ? QByteArray("qt-vid-sink") : portName.toUtf8();
    state->pool = pjsua_pool_create(nameUtf8.constData(), 4096, 4096);
    if (!state->pool) {
        return false;
    }

    pj_str_t pjName;
    pj_strdup2(state->pool, &pjName, nameUtf8.constData());
    pj_bzero(&state->port, sizeof(state->port));
    pjmedia_port_info_init2(&state->port.info,
                            &pjName,
                            PJMEDIA_SIG_CLASS_PORT_VID('Q', 'T'),
                            PJMEDIA_DIR_RENDER,
                            &sinkFmt);

    auto* holder = new std::shared_ptr<PortState>(state);
    state->port.put_frame = &VideoFrameSink::onPutFrame;
    state->port.get_frame = nullptr;
    state->port.on_destroy = &VideoFrameSink::onPortDestroy;
    state->port.port_data.pdata = holder;
    state->callback = std::move(callback);
    state->srcSlot = srcSlot;
    state->active.store(true, std::memory_order_release);

    // PJSIP 2.18 video conference bridge requires a group lock on every port for async refcounting.
    pj_status_t status = pjmedia_port_init_grp_lock(&state->port, state->pool, nullptr);
    if (status != PJ_SUCCESS) {
        state->active.store(false, std::memory_order_release);
        pj_pool_release(state->pool);
        state->pool = nullptr;
        delete holder;
        return false;
    }

    status = pjsua_vid_conf_add_port(state->pool, &state->port, nullptr, &state->sinkSlot);
    if (status != PJ_SUCCESS) {
        state->active.store(false, std::memory_order_release);
        pjmedia_port_destroy(&state->port);
        return false;
    }

    status = pjsua_vid_conf_connect(srcSlot, state->sinkSlot, nullptr);
    if (status != PJ_SUCCESS) {
        state->active.store(false, std::memory_order_release);
        pjsua_vid_conf_remove_port(state->sinkSlot);
        pjmedia_port_destroy(&state->port);
        return false;
    }

    std::lock_guard<std::mutex> lock(m_mutex);
    m_current = state;
    return true;
}

void VideoFrameSink::detach() {
    std::shared_ptr<PortState> oldState;
    {
        std::lock_guard<std::mutex> lock(m_mutex);
        oldState = std::move(m_current);
        if (oldState) {
            oldState->active.store(false, std::memory_order_release);
            std::lock_guard<std::mutex> cbLock(oldState->cbMutex);
            oldState->callback = nullptr;
        }
    }

    if (oldState) {
        if (oldState->sinkSlot != PJSUA_INVALID_ID) {
            if (oldState->srcSlot != PJSUA_INVALID_ID) {
                pjsua_vid_conf_disconnect(oldState->srcSlot, oldState->sinkSlot);
            }
            pjsua_vid_conf_remove_port(oldState->sinkSlot);
        }
        // Release our reference on the port's group lock; onPortDestroy will clean up the pool
        // once vid_conf finishes removing the port and calls pjmedia_port_dec_ref().
        pjmedia_port_destroy(&oldState->port);
    }
}

bool VideoFrameSink::isAttached() const {
    std::lock_guard<std::mutex> lock(m_mutex);
    return m_current != nullptr && m_current->active.load(std::memory_order_acquire);
}

pjsua_conf_port_id VideoFrameSink::sourceSlot() const {
    std::lock_guard<std::mutex> lock(m_mutex);
    return m_current ? m_current->srcSlot : PJSUA_INVALID_ID;
}

void VideoFrameSink::handleVidConfOpCompleted(const pjmedia_vid_conf_op_info* /*info*/) {
    // Lifecycle is managed deterministically via pjmedia_port_init_grp_lock + onPortDestroy.
}

void VideoFrameSink::releaseAllRetiredPools() {
    std::lock_guard<std::mutex> lock(m_mutex);
    m_current.reset();
}

pj_status_t VideoFrameSink::onPortDestroy(pjmedia_port* port) {
    if (!port) {
        return PJ_SUCCESS;
    }
    auto* holder = static_cast<std::shared_ptr<PortState>*>(port->port_data.pdata);
    port->port_data.pdata = nullptr;
    if (holder) {
        std::shared_ptr<PortState> state = std::move(*holder);
        delete holder;
        if (state && state->pool) {
            pj_pool_t* pool = state->pool;
            state->pool = nullptr;
            pj_pool_release(pool);
        }
    }
    return PJ_SUCCESS;
}

pj_status_t VideoFrameSink::onPutFrame(pjmedia_port* port, pjmedia_frame* frame) {
    if (!port || !frame || frame->type != PJMEDIA_FRAME_TYPE_VIDEO || !frame->buf || frame->size == 0) {
        return PJ_SUCCESS;
    }

    auto* holder = static_cast<std::shared_ptr<PortState>*>(port->port_data.pdata);
    if (!holder || !(*holder)) {
        return PJ_SUCCESS;
    }
    PortState* state = holder->get();
    if (!state->active.load(std::memory_order_acquire)) {
        return PJ_SUCCESS;
    }

    const qint64 nowMs = QDateTime::currentMSecsSinceEpoch();
    if (nowMs - state->lastEmitMs < 20) {
        return PJ_SUCCESS;
    }
    state->lastEmitMs = nowMs;

    QImage img = convertFrameToQImage(port->info.fmt, frame);
    if (img.isNull()) {
        return PJ_SUCCESS;
    }

    FrameCallback cb;
    {
        std::lock_guard<std::mutex> cbLock(state->cbMutex);
        cb = state->callback;
    }
    if (cb && state->active.load(std::memory_order_acquire)) {
        cb(img);
    }
    return PJ_SUCCESS;
}

QImage VideoFrameSink::convertFrameToQImage(const pjmedia_format& fmt, const pjmedia_frame* frame) {
    const auto* vfd = pjmedia_format_get_video_format_detail(&fmt, PJ_TRUE);
    if (!vfd || vfd->size.w == 0 || vfd->size.h == 0) {
        return {};
    }

    const int w = static_cast<int>(vfd->size.w);
    const int h = static_cast<int>(vfd->size.h);
    const auto* src = static_cast<const uint8_t*>(frame->buf);
    const size_t srcBytes = static_cast<size_t>(frame->size);

    QImage img(w, h, QImage::Format_RGB32);
    if (img.isNull()) {
        return {};
    }

    if (fmt.id == PJMEDIA_FORMAT_I420 || fmt.id == PJMEDIA_FORMAT_YV12) {
        const size_t ySize = static_cast<size_t>(w) * static_cast<size_t>(h);
        const int uvW = (w + 1) / 2;
        const int uvH = (h + 1) / 2;
        const size_t uvSize = static_cast<size_t>(uvW) * static_cast<size_t>(uvH);
        if (srcBytes < ySize + 2 * uvSize) {
            return {};
        }

        const uint8_t* yPlane = src;
        const uint8_t* uPlane = (fmt.id == PJMEDIA_FORMAT_I420) ? (src + ySize) : (src + ySize + uvSize);
        const uint8_t* vPlane = (fmt.id == PJMEDIA_FORMAT_I420) ? (src + ySize + uvSize) : (src + ySize);

        for (int y = 0; y < h; ++y) {
            auto* dstLine = reinterpret_cast<QRgb*>(img.scanLine(y));
            const uint8_t* yRow = yPlane + static_cast<size_t>(y) * w;
            const uint8_t* uRow = uPlane + static_cast<size_t>(y >> 1) * uvW;
            const uint8_t* vRow = vPlane + static_cast<size_t>(y >> 1) * uvW;
            for (int x = 0; x < w; ++x) {
                dstLine[x] = yuvToRgb(yRow[x], uRow[x >> 1], vRow[x >> 1]);
            }
        }
        return img;
    }

    if (fmt.id == PJMEDIA_FORMAT_NV12) {
        const size_t ySize = static_cast<size_t>(w) * static_cast<size_t>(h);
        const int uvStride = ((w + 1) / 2) * 2;
        const int uvH = (h + 1) / 2;
        if (srcBytes < ySize + static_cast<size_t>(uvStride) * uvH) {
            return {};
        }
        const uint8_t* yPlane = src;
        const uint8_t* uvPlane = src + ySize;
        for (int y = 0; y < h; ++y) {
            auto* dstLine = reinterpret_cast<QRgb*>(img.scanLine(y));
            const uint8_t* yRow = yPlane + static_cast<size_t>(y) * w;
            const uint8_t* uvRow = uvPlane + static_cast<size_t>(y >> 1) * uvStride;
            for (int x = 0; x < w; ++x) {
                const int uvIdx = (x & ~1);
                dstLine[x] = yuvToRgb(yRow[x], uvRow[uvIdx], uvRow[uvIdx + 1]);
            }
        }
        return img;
    }

    if (fmt.id == PJMEDIA_FORMAT_YUY2 || fmt.id == PJMEDIA_FORMAT_UYVY) {
        const size_t rowBytes = static_cast<size_t>(w) * 2;
        if (srcBytes < rowBytes * static_cast<size_t>(h)) {
            return {};
        }
        const bool isYuy2 = (fmt.id == PJMEDIA_FORMAT_YUY2);
        for (int y = 0; y < h; ++y) {
            auto* dstLine = reinterpret_cast<QRgb*>(img.scanLine(y));
            const uint8_t* row = src + static_cast<size_t>(y) * rowBytes;
            for (int x = 0; x + 1 < w; x += 2) {
                const uint8_t* p = row + static_cast<size_t>(x) * 2;
                const int y0 = isYuy2 ? p[0] : p[1];
                const int u = isYuy2 ? p[1] : p[0];
                const int y1 = isYuy2 ? p[2] : p[3];
                const int v = isYuy2 ? p[3] : p[2];
                dstLine[x] = yuvToRgb(y0, u, v);
                dstLine[x + 1] = yuvToRgb(y1, u, v);
            }
        }
        return img;
    }

    if (fmt.id == PJMEDIA_FORMAT_RGB24) {
        const size_t rowBytes = static_cast<size_t>(w) * 3;
        if (srcBytes < rowBytes * static_cast<size_t>(h)) {
            return {};
        }
        for (int y = 0; y < h; ++y) {
            auto* dstLine = reinterpret_cast<QRgb*>(img.scanLine(y));
            const uint8_t* row = src + static_cast<size_t>(y) * rowBytes;
            for (int x = 0; x < w; ++x) {
                const uint8_t* p = row + static_cast<size_t>(x) * 3;
                dstLine[x] = qRgb(p[0], p[1], p[2]);
            }
        }
        return img;
    }

    if (fmt.id == PJMEDIA_FORMAT_RGBA || fmt.id == PJMEDIA_FORMAT_BGRA) {
        const size_t rowBytes = static_cast<size_t>(w) * 4;
        if (srcBytes < rowBytes * static_cast<size_t>(h)) {
            return {};
        }
        const bool isRgba = (fmt.id == PJMEDIA_FORMAT_RGBA);
        for (int y = 0; y < h; ++y) {
            auto* dstLine = reinterpret_cast<QRgb*>(img.scanLine(y));
            const uint8_t* row = src + static_cast<size_t>(y) * rowBytes;
            for (int x = 0; x < w; ++x) {
                const uint8_t* p = row + static_cast<size_t>(x) * 4;
                dstLine[x] = isRgba ? qRgb(p[0], p[1], p[2]) : qRgb(p[2], p[1], p[0]);
            }
        }
        return img;
    }

    return {};
}

}  // namespace bupt
