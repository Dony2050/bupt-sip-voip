#pragma once

#include "SipTypes.h"

namespace bupt {

// Parsing for the application-level inspector only. PJSIP still handles all
// protocol processing. No received or transmitted datagram is changed.
QString mediaSummary(const QosSnapshot& stats, bool videoSending, int remoteFrames);
void describeSignal(SipPacketRecord& packet);
QString requestTiming(const QList<SipPacketRecord>& packets, int index);

}  // namespace bupt
