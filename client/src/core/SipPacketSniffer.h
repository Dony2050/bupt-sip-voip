#pragma once

#include "SipTypes.h"

#include <functional>

namespace bupt {

class SipPacketSniffer {
public:
    using PacketCallback = std::function<void(const SipPacketRecord&)>;

    SipPacketSniffer() = default;
    ~SipPacketSniffer();

    SipPacketSniffer(const SipPacketSniffer&) = delete;
    SipPacketSniffer& operator=(const SipPacketSniffer&) = delete;

    bool registerModule(PacketCallback callback);
    void unregisterModule();
    bool isRegistered() const;
    void resetCounter();

private:
    bool m_registered = false;
};

}  // namespace bupt
