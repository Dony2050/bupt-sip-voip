# BUPT VoIP/SIP Call Center & STUN/TURN NAT-Traversal Testbed

Self-contained SIP Registrar, Stateful Proxy, Instant Messaging / Presence router, built-in IVR Echo/Tone UAS (`12345`), and `coturn` STUN/TURN server for the BUPT Computer Networks VoIP/SIP project.

## Directory Layout

```text
server/
├── sip_server/
│   ├── bupt_sip_server.py      # Pure Python 3 stdlib asyncio RFC 3261 SIP + IVR server
│   ├── accounts.example.json   # Example JSON user account table
│   └── Dockerfile              # Optional container build
├── turn_server/
│   └── turnserver.conf         # coturn STUN/TURN configuration (UDP/TCP 3478)
├── tests/
│   └── test_sip_server.py      # Comprehensive RFC 3261 / NAT / IM / IVR integration tests
├── start_testbed.sh            # Starts SIP server + coturn with real OPTIONS & STUN health checks
├── stop_testbed.sh             # Gracefully stops testbed processes
├── docker-compose.yml          # Optional Docker deployment (SIP + coturn)
└── README.md
```

## Features Implemented

### 1. BUPT SIP Server (`sip_server/bupt_sip_server.py`)
- **Zero external dependencies**: Pure Python 3.9+ standard library (`asyncio`, `hashlib`, `struct`, `socket`). Supports both **UDP** and **TCP** SIP signaling on the same port (`5060` by default).
- **RFC 3261 Registration & Digest MD5 Authentication** (`realm="bupt-voip"`):
  - First `REGISTER` without `Authorization` -> `401 Unauthorized` with `WWW-Authenticate: Digest realm="bupt-voip", nonce="<random>", algorithm=MD5`.
  - Authenticated `REGISTER` -> validates MD5 HA1/HA2/response (supporting both classic RFC 2617 and `qop=auth`), stores NAT-aware Contact binding, replies `200 OK` with `Contact: <...>;expires=300` and `Server: BUPT-SIP-Server/1.0`.
  - Immediately dispatches an `OPTIONS` keep-alive ping to newly registered endpoints (mirroring BUPT Freeiris2/Asterisk lecture slides) and repeats every 30s (`--options-interval`).
- **RFC 3261 + RFC 3581 NAT Handling**:
  - Stamps `received=<src_ip>` on every incoming topmost `Via` header and populates `rport=<src_port>` whenever `;rport` is present.
  - Performs symmetrical response routing back to `received:rport`.
- **Stateful Call Proxy & Mid-Dialog Routing**:
  - Proxies `INVITE`, `re-INVITE` (Hold/Resume & video stream upgrades), `180 Ringing`, `183 Session Progress`, `200 OK`, `4xx/5xx/6xx`, `ACK` (distinguishing end-to-end 2xx ACK vs hop-by-hop non-2xx ACK), `CANCEL`, `BYE`, `UPDATE`, `INFO`, and `REFER`.
  - Inserts `Record-Route: <sip:<ip>:<port>;lr>` (with RFC 5658 double Record-Route when bridging UDP/TCP) and preserves complete audio/video/ICE SDP payloads untouched.
  - 4-tier in-dialog routing (`Route` -> Dialog table -> Registered Contact -> Request-URI) guarantees reliable localhost multi-port and behind-NAT signaling.
- **Instant Messaging & Presence**:
  - Proxies RFC 3428 `MESSAGE` (including UTF-8 Chinese text) between registered users and relays `200 OK`.
  - Cleanly answers `SUBSCRIBE`, `NOTIFY`, and `PUBLISH` with `200 OK` for PJSIP buddy lists.
- **Built-in IVR / Test Extension `12345`**:
  - Acts as a full SIP UAS for `sip:12345@<server>` (`100 Trying` -> `180 Ringing` -> `200 OK` with RFC 3264 compliant PCMU/PCMA SDP answer, rejecting extra video `m=` lines cleanly with port `0`).
  - Streams real RFC 3550 20ms G.711 PCMU/PCMA RTP packets playing a 440Hz/880Hz welcome chime and dynamically echoes incoming caller audio via symmetric RTP.

### 2. Default Accounts & Credentials

| Service | Parameter | Default Value |
| :--- | :--- | :--- |
| **SIP Server** | Host / Port | `127.0.0.1:5060` (UDP + TCP) |
| **SIP Server** | Digest Realm | `bupt-voip` |
| **SIP Accounts** | Extension `3001` | `3001` / `bupt3001` |
| **SIP Accounts** | Extension `3002` | `3002` / `bupt3002` |
| **SIP Accounts** | Extension `3003` | `3003` / `bupt3003` |
| **SIP Accounts** | Named Users | `alice` / `bupt1234`, `bob` / `bupt1234` |
| **Built-in IVR** | Test Extension | `sip:12345@127.0.0.1:5060` |
| **STUN/TURN (`coturn`)** | Host / Port | `127.0.0.1:3478` (UDP + TCP) |
| **STUN/TURN (`coturn`)** | Realm / Credentials | `bupt-voip.local` / `bupt` : `bupt2026` |

## Quick Start

### Start Local Testbed (SIP + coturn)
```bash
./server/start_testbed.sh
```

Custom port / LAN IP example (for cross-machine macOS <-> Windows testing):
```bash
./server/start_testbed.sh --sip-port 5060 --advertised-ip 192.168.1.100 --lan-ip 192.168.1.100
```

Stop testbed:
```bash
./server/stop_testbed.sh
```

### Run SIP Server Directly in Foreground
```bash
python3 ./server/sip_server/bupt_sip_server.py \
  --host 0.0.0.0 \
  --port 5060 \
  --log-level INFO \
  --log-file ./server/logs/sip_server.log
```

Add custom accounts via CLI or JSON:
```bash
python3 ./server/sip_server/bupt_sip_server.py \
  --accounts-file ./server/sip_server/accounts.example.json \
  --account 3004:bupt3004
```

### Optional Docker Deployment
```bash
cd ./server && docker compose up --build -d
```

## Automated Verification Suite

Run the full RFC 3261 / NAT / Call / IM / IVR RTP test suite:
```bash
python3 ./server/tests/test_sip_server.py
```
