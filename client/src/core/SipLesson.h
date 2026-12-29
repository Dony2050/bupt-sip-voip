#pragma once

#include "SipTypes.h"

namespace bupt {

// Plain text only. All fields come from the redacted record.
struct SipLesson {
    QString method;
    QString title;
    QString meaning;
    QString key;
};

SipLesson explainSip(const SipPacketRecord& packet, const QList<SipPacketRecord>& history);
}  // namespace bupt
