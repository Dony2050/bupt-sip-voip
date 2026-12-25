#pragma once

#include "SipTypes.h"

#include <pjsua-lib/pjsua.h>

namespace bupt {

class MediaStatsCollector {
public:
    MediaStatsCollector() = default;

    void reset();
    QosSnapshot collect(pjsua_call_id callId);

private:
    pjsua_call_id m_lastCallId = PJSUA_INVALID_ID;
    qint64 m_prevTimestampMs = 0;
    quint64 m_prevAudioTxBytes = 0;
    quint64 m_prevAudioRxBytes = 0;
    quint64 m_prevVideoTxBytes = 0;
    quint64 m_prevVideoRxBytes = 0;
};

}  // namespace bupt
