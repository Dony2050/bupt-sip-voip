#pragma once

#include <QImage>
#include <QString>

#include <pjsua-lib/pjsua.h>

#include <atomic>
#include <functional>
#include <memory>
#include <mutex>

namespace bupt {

/**
 * Registers a headless, cross-platform PJMEDIA video renderer device
 * ("QtSink Renderer") so PJSIP creates internal video windows without
 * spawning SDL/Cocoa/Win32 windows on background threads.
 *
 * Returns the assigned pjmedia_vid_dev_index, or PJMEDIA_VID_INVALID_DEV on failure.
 */
pjmedia_vid_dev_index ensureQtNullRendererRegistered();

/**
 * Unregisters the custom headless QtSink video renderer factory (safe to call on shutdown).
 */
void unregisterQtNullRenderer();

/**
 * Attaches a custom pjmedia_port sink directly to PJSIP 2.18's Video Conference Bridge
 * (pjsua_vid_conf_add_port + pjsua_vid_conf_connect), decodes raw YUV/RGB frames to
 * QImage::Format_RGB32 with zero extra dependencies, and forwards them via callback.
 */
class VideoFrameSink {
public:
    using FrameCallback = std::function<void(const QImage&)>;

    VideoFrameSink() = default;
    ~VideoFrameSink();

    VideoFrameSink(const VideoFrameSink&) = delete;
    VideoFrameSink& operator=(const VideoFrameSink&) = delete;

    bool attachToConfSlot(pjsua_conf_port_id srcSlot,
                          const QString& portName,
                          FrameCallback callback);
    void detach();
    bool isAttached() const;
    pjsua_conf_port_id sourceSlot() const;

    void handleVidConfOpCompleted(const pjmedia_vid_conf_op_info* info);
    void releaseAllRetiredPools();

private:
    struct PortState {
        pj_pool_t* pool = nullptr;
        pjmedia_port port{};
        pjsua_conf_port_id srcSlot = PJSUA_INVALID_ID;
        pjsua_conf_port_id sinkSlot = PJSUA_INVALID_ID;
        std::atomic<bool> active{false};
        std::mutex cbMutex;
        FrameCallback callback;
        qint64 lastEmitMs = 0;
    };

    static pj_status_t onPutFrame(pjmedia_port* port, pjmedia_frame* frame);
    static pj_status_t onPortDestroy(pjmedia_port* port);
    static bool isNativelySupportedFormat(pj_uint32_t fmtId);
    static QImage convertFrameToQImage(const pjmedia_format& fmt, const pjmedia_frame* frame);

    mutable std::mutex m_mutex;
    std::shared_ptr<PortState> m_current;
};

}  // namespace bupt
