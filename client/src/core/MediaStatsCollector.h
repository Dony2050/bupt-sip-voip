#pragma once

#include "SipTypes.h"

#include <pjsua-lib/pjsua.h>
#include <QElapsedTimer>

namespace bupt {

class MediaStatsCollector {
public:
    MediaStatsCollector() = default;

    void reset();
    QosSnapshot collect(pjsua_call_id callId);

private:
    pjsua_call_id m_lastCallId = PJSUA_INVALID_ID;
    struct Counters {
        quint64 tx = 0;
        quint64 rx = 0;
        quint32 ssrc = 0;
        bool valid = false;
        bool expecting = false;
        quint32 received = 0;
        qint64 quietMs = 0;
    };
    QElapsedTimer m_interval;
    Counters m_audio;
    Counters m_video;
};

}  // namespace bupt
