#!/usr/bin/env python3
"""
Comprehensive RFC 3261 / NAT / Call Proxy / IM / Presence / IVR 12345
unit and integration test suite for bupt_sip_server.py.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import socket
import struct
import sys
import tempfile
import unittest
from typing import List, Optional, Tuple

SERVER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "sip_server"))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

from bupt_sip_server import (  # noqa: E402
    BuptSipServer,
    _is_usable_lan_ipv4,
    build_ivr_sdp_answer,
    build_response,
    ServerConfig,
    SipMessage,
    compute_digest_response,
    parse_auth_header,
    parse_sdp,
    parse_via,
)


class MockUdpSipClient(asyncio.DatagramProtocol):
    """Lightweight asyncio UDP SIP endpoint for real socket-level testing."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.transport: Optional[asyncio.DatagramTransport] = None
        self.queue: asyncio.Queue[Tuple[SipMessage, Tuple[str, int]]] = asyncio.Queue()
        self.port: int = 0

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> None:
        transport, _ = await self.loop.create_datagram_endpoint(
            lambda: self, local_addr=(host, port)
        )
        self.transport = transport  # type: ignore[assignment]
        self.port = transport.get_extra_info("socket").getsockname()[1]

    def close(self) -> None:
        if self.transport is not None:
            self.transport.close()
            self.transport = None

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        msg = SipMessage.parse(data)
        if msg is not None:
            self.queue.put_nowait((msg, addr))

    def send(self, msg: SipMessage, server_port: int, host: str = "127.0.0.1") -> None:
        assert self.transport is not None
        self.transport.sendto(msg.serialize(), (host, server_port))

    async def recv(self, timeout: float = 3.0) -> Tuple[SipMessage, Tuple[str, int]]:
        return await asyncio.wait_for(self.queue.get(), timeout=timeout)

    async def recv_matching(
        self,
        predicate,
        timeout: float = 3.0,
    ) -> Tuple[SipMessage, Tuple[str, int]]:
        """Read messages until predicate(msg) is True (ignoring unrelated pings)."""
        deadline = self.loop.time() + timeout
        buffered: List[Tuple[SipMessage, Tuple[str, int]]] = []
        try:
            while True:
                remaining = deadline - self.loop.time()
                if remaining <= 0:
                    raise asyncio.TimeoutError("Timed out waiting for matching SIP message")
                item = await asyncio.wait_for(self.queue.get(), timeout=remaining)
                if predicate(item[0]):
                    return item
                buffered.append(item)
        finally:
            for b in buffered:
                self.queue.put_nowait(b)


class MockRtpReceiver(asyncio.DatagramProtocol):
    """Captures real UDP RTP packets sent by IVR 12345."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.transport: Optional[asyncio.DatagramTransport] = None
        self.packets: List[Tuple[bytes, Tuple[str, int]]] = []
        self.port: int = 0
        self._event = asyncio.Event()

    async def start(self) -> None:
        transport, _ = await self.loop.create_datagram_endpoint(
            lambda: self, local_addr=("127.0.0.1", 0)
        )
        self.transport = transport  # type: ignore[assignment]
        self.port = transport.get_extra_info("socket").getsockname()[1]

    def close(self) -> None:
        if self.transport is not None:
            self.transport.close()
            self.transport = None

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        self.packets.append((data, addr))
        self._event.set()

    async def wait_for_packets(self, count: int, timeout: float = 3.0) -> List[Tuple[bytes, Tuple[str, int]]]:
        deadline = self.loop.time() + timeout
        while len(self.packets) < count:
            self._event.clear()
            rem = deadline - self.loop.time()
            if rem <= 0:
                break
            try:
                await asyncio.wait_for(self._event.wait(), timeout=rem)
            except asyncio.TimeoutError:
                break
        return list(self.packets)


async def register_client(
    client: MockUdpSipClient,
    server_port: int,
    user: str,
    password: str,
    use_qop: bool = False,
    expires: int = 300,
    via_host: str = "127.0.0.1",
    via_port: Optional[int] = None,
    to_user: Optional[str] = None,
) -> Tuple[SipMessage, SipMessage, Optional[SipMessage]]:
    """Perform full REGISTER -> 401 -> Digest MD5 REGISTER -> 200 OK (+ OPTIONS)."""
    vport = via_port if via_port is not None else client.port
    call_id = f"reg-{user}-{secrets.token_hex(6)}"
    from_tag = f"ft-{secrets.token_hex(4)}"
    ruri = f"sip:127.0.0.1:{server_port}"

    req1 = SipMessage(
        is_request=True,
        method="REGISTER",
        request_uri=ruri,
        headers=[
            ("Via", f"SIP/2.0/UDP {via_host}:{vport};rport;branch=z9hG4bK-{secrets.token_hex(6)}"),
            ("Max-Forwards", "70"),
            ("From", f"<sip:{user}@127.0.0.1>;tag={from_tag}"),
            ("To", f"<sip:{to_user or user}@127.0.0.1>"),
            ("Call-ID", call_id),
            ("CSeq", "1 REGISTER"),
            ("Contact", f"<sip:{user}@127.0.0.1:{client.port};ob>"),
            ("Expires", str(expires)),
            ("User-Agent", "PJSIP-MockTest/2.18"),
        ],
    )
    client.send(req1, server_port)
    resp401, _ = await client.recv_matching(
        lambda m: (not m.is_request) and m.call_id() == call_id
    )
    assert resp401.status_code == 401, f"Expected 401, got {resp401.status_code}"

    www_auth = resp401.get_header("WWW-Authenticate") or ""
    scheme, params = parse_auth_header(www_auth)
    assert scheme.lower() == "digest"
    realm = params["realm"]
    nonce = params["nonce"]

    if use_qop:
        nc = "00000001"
        cnonce = secrets.token_hex(6)
        digest = compute_digest_response(
            username=user,
            realm=realm,
            password=password,
            method="REGISTER",
            uri=ruri,
            nonce=nonce,
            qop="auth",
            nc=nc,
            cnonce=cnonce,
        )
        auth_val = (
            f'Digest username="{user}", realm="{realm}", nonce="{nonce}", '
            f'uri="{ruri}", response="{digest}", algorithm=MD5, '
            f'qop=auth, nc={nc}, cnonce="{cnonce}"'
        )
    else:
        digest = compute_digest_response(
            username=user,
            realm=realm,
            password=password,
            method="REGISTER",
            uri=ruri,
            nonce=nonce,
        )
        auth_val = (
            f'Digest username="{user}", realm="{realm}", nonce="{nonce}", '
            f'uri="{ruri}", response="{digest}", algorithm=MD5'
        )

    req2 = SipMessage(
        is_request=True,
        method="REGISTER",
        request_uri=ruri,
        headers=[
            ("Via", f"SIP/2.0/UDP {via_host}:{vport};rport;branch=z9hG4bK-{secrets.token_hex(6)}"),
            ("Max-Forwards", "70"),
            ("From", f"<sip:{user}@127.0.0.1>;tag={from_tag}"),
            ("To", f"<sip:{to_user or user}@127.0.0.1>"),
            ("Call-ID", call_id),
            ("CSeq", "2 REGISTER"),
            ("Contact", f"<sip:{user}@127.0.0.1:{client.port};ob>"),
            ("Expires", str(expires)),
            ("Authorization", auth_val),
            ("User-Agent", "PJSIP-MockTest/2.18"),
        ],
    )
    client.send(req2, server_port)
    resp200, _ = await client.recv_matching(
        lambda m: (not m.is_request) and m.call_id() == call_id
    )

    options_req: Optional[SipMessage] = None
    if resp200.status_code == 200 and expires > 0:
        options_req, _ = await client.recv_matching(
            lambda m: m.is_request and m.method == "OPTIONS",
            timeout=2.0,
        )
        # Reply 200 OK to server's OPTIONS keep-alive ping
        opt_ok = SipMessage(
            is_request=False,
            status_code=200,
            reason_phrase="OK",
            headers=[
                ("Via", options_req.get_vias()[0]),
                ("From", options_req.get_header("From") or ""),
                ("To", (options_req.get_header("To") or "") + ";tag=optok"),
                ("Call-ID", options_req.call_id()),
                ("CSeq", options_req.get_header("CSeq") or "1 OPTIONS"),
            ],
        )
        client.send(opt_ok, server_port)

    return resp401, resp200, options_req


class TestBuptSipServer(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.log_file = os.path.join(self.tmpdir.name, "sip_test.log")
        self.cfg = ServerConfig(
            host="127.0.0.1",
            port=0,  # OS-assigned ephemeral port for conflict-free tests
            advertised_ip="127.0.0.1",
            enable_tcp=True,
            options_interval=0.0,  # Immediate OPTIONS tested explicitly
            send_immediate_options=True,
            ivr_ring_ms=30,
            log_level="INFO",
            log_file=self.log_file,
        )
        self.server = BuptSipServer(self.cfg)
        await self.server.start()
        self.port = self.server.bound_port
        self.loop = asyncio.get_running_loop()
        self.clients: List[MockUdpSipClient] = []

    async def asyncTearDown(self) -> None:
        for c in self.clients:
            c.close()
        await self.server.stop()
        self.tmpdir.cleanup()

    async def make_client(self) -> MockUdpSipClient:
        c = MockUdpSipClient(self.loop)
        await c.start()
        self.clients.append(c)
        return c

    # 1. REGISTER -> 401 -> Digest MD5 REGISTER -> 200 OK + OPTIONS
    async def test_01_register_digest_auth_and_options(self) -> None:
        uac1 = await self.make_client()
        resp401, resp200, opt_req = await register_client(
            uac1, self.port, "3001", "bupt3001", use_qop=False
        )

        # Verify 401 challenge format matches BUPT slides
        www = resp401.get_header("WWW-Authenticate") or ""
        self.assertIn('realm="bupt-voip"', www)
        self.assertIn("nonce=", www)
        self.assertIn("algorithm=MD5", www)

        # Verify 200 OK headers
        self.assertEqual(resp200.status_code, 200)
        self.assertEqual(resp200.get_header("Server"), "BUPT-SIP-Server/1.0")
        contact_hdr = resp200.get_header("Contact") or ""
        self.assertIn(f"sip:3001@127.0.0.1:{uac1.port};ob", contact_hdr)
        self.assertIn("expires=300", contact_hdr)

        # Verify immediate OPTIONS keep-alive ping
        self.assertIsNotNone(opt_req)
        assert opt_req is not None
        self.assertEqual(opt_req.method, "OPTIONS")
        self.assertIn("3001", opt_req.request_uri)
        await asyncio.sleep(0.05)
        self.assertGreater(self.server.registrations["3001"].last_options_ok, 0.0)

        # Also test qop=auth Digest MD5 with 3002
        uac2 = await self.make_client()
        _, resp200_2, opt_req_2 = await register_client(
            uac2, self.port, "3002", "bupt3002", use_qop=True
        )
        self.assertEqual(resp200_2.status_code, 200)
        self.assertIsNotNone(opt_req_2)

        # Wrong password must be rejected with 403 Forbidden
        uac_bad = await self.make_client()
        _, resp_bad, _ = await register_client(
            uac_bad, self.port, "3003", "wrongpass"
        )
        self.assertEqual(resp_bad.status_code, 403)

    # 2. Via received & rport NAT injection verification
    async def test_02_via_received_and_rport_injection(self) -> None:
        uac = await self.make_client()
        # Advertise a spoofed private LAN IP & port in Via with bare ;rport
        call_id = f"nat-{secrets.token_hex(6)}"
        req = SipMessage(
            is_request=True,
            method="REGISTER",
            request_uri=f"sip:127.0.0.1:{self.port}",
            headers=[
                ("Via", "SIP/2.0/UDP 192.168.99.42:19999;rport;branch=z9hG4bK-nat01"),
                ("Max-Forwards", "70"),
                ("From", "<sip:alice@127.0.0.1>;tag=nat1"),
                ("To", "<sip:alice@127.0.0.1>"),
                ("Call-ID", call_id),
                ("CSeq", "1 REGISTER"),
                ("Contact", f"<sip:alice@192.168.99.42:19999>"),
            ],
        )
        uac.send(req, self.port)

        # Must be routed symmetrically back to uac's REAL (127.0.0.1, uac.port)!
        resp, _ = await uac.recv_matching(lambda m: m.call_id() == call_id)
        self.assertEqual(resp.status_code, 401)

        top_via = parse_via(resp.get_vias()[0])
        self.assertEqual(top_via.get_param("received"), "127.0.0.1")
        self.assertEqual(top_via.get_param("rport"), str(uac.port))

        # Request WITHOUT ;rport should still receive received=127.0.0.1 (no rport added)
        call_id2 = f"nat-norport-{secrets.token_hex(6)}"
        req2 = SipMessage(
            is_request=True,
            method="OPTIONS",
            request_uri=f"sip:127.0.0.1:{self.port}",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{uac.port};branch=z9hG4bK-nat02"),
                ("Max-Forwards", "70"),
                ("From", "<sip:alice@127.0.0.1>;tag=nat2"),
                ("To", f"<sip:127.0.0.1:{self.port}>"),
                ("Call-ID", call_id2),
                ("CSeq", "1 OPTIONS"),
            ],
        )
        uac.send(req2, self.port)
        resp2, _ = await uac.recv_matching(lambda m: m.call_id() == call_id2)
        self.assertEqual(resp2.status_code, 200)
        top_via2 = parse_via(resp2.get_vias()[0])
        self.assertEqual(top_via2.get_param("received"), "127.0.0.1")
        self.assertFalse(top_via2.has_param("rport"))

    # 3. Dual mock UAC INVITE -> 100 -> 180 -> 200 -> ACK -> re-INVITE -> 200 -> ACK -> MESSAGE -> 200 -> BYE -> 200
    async def test_03_dual_uac_call_reinvite_message_bye(self) -> None:
        caller = await self.make_client()
        callee = await self.make_client()

        await register_client(caller, self.port, "3001", "bupt3001")
        await register_client(callee, self.port, "3002", "bupt3002")

        call_id = f"call-{secrets.token_hex(8)}"
        caller_tag = "tag-caller-3001"
        callee_tag = "tag-callee-3002"

        offer_sdp = (
            "v=0\r\n"
            "o=3001 1001 1001 IN IP4 127.0.0.1\r\n"
            "s=BUPT Audio+Video Call\r\n"
            "c=IN IP4 127.0.0.1\r\n"
            "t=0 0\r\n"
            "m=audio 40000 RTP/AVP 0 8 101\r\n"
            "a=rtpmap:0 PCMU/8000\r\n"
            "a=sendrecv\r\n"
            "m=video 40002 RTP/AVP 96\r\n"
            "a=rtpmap:96 H264/90000\r\n"
            "a=ice-ufrag:bupt1\r\n"
            "a=ice-pwd:buptsecretpassword123456\r\n"
            "a=sendrecv\r\n"
        ).encode("utf-8")

        # --- Initial INVITE ---
        inv = SipMessage(
            is_request=True,
            method="INVITE",
            request_uri=f"sip:3002@127.0.0.1:{self.port}",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-inv1"),
                ("Max-Forwards", "70"),
                ("From", f"<sip:3001@127.0.0.1>;tag={caller_tag}"),
                ("To", "<sip:3002@127.0.0.1>"),
                ("Call-ID", call_id),
                ("CSeq", "1 INVITE"),
                ("Contact", f"<sip:3001@127.0.0.1:{caller.port};ob>"),
                ("Content-Type", "application/sdp"),
            ],
            body=offer_sdp,
        )
        caller.send(inv, self.port)

        # Caller receives 100 Trying
        trying, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.call_id() == call_id
        )
        self.assertEqual(trying.status_code, 100)

        # Callee receives proxied INVITE with Record-Route & exact SDP
        proxied_inv, _ = await callee.recv_matching(
            lambda m: m.is_request and m.method == "INVITE" and m.call_id() == call_id
        )
        self.assertEqual(proxied_inv.body, offer_sdp)
        rr_headers = proxied_inv.get_headers("Record-Route")
        self.assertEqual(len(rr_headers), 1)
        self.assertIn(f"sip:127.0.0.1:{self.port};lr", rr_headers[0])
        self.assertEqual(len(proxied_inv.get_vias()), 2)

        # Callee sends 180 Ringing
        ringing = SipMessage(
            is_request=False,
            status_code=180,
            reason_phrase="Ringing",
            headers=[
                *[("Via", v) for v in proxied_inv.get_vias()],
                ("Record-Route", rr_headers[0]),
                ("From", proxied_inv.get_header("From") or ""),
                ("To", f"<sip:3002@127.0.0.1>;tag={callee_tag}"),
                ("Call-ID", call_id),
                ("CSeq", "1 INVITE"),
                ("Contact", f"<sip:3002@127.0.0.1:{callee.port};ob>"),
            ],
        )
        callee.send(ringing, self.port)
        c_ring, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.status_code == 180 and m.call_id() == call_id
        )
        self.assertEqual(len(c_ring.get_vias()), 1)

        # Callee sends 200 OK with SDP answer
        answer_sdp = offer_sdp.replace(b"40000", b"41000").replace(b"40002", b"41002")
        ok200 = SipMessage(
            is_request=False,
            status_code=200,
            reason_phrase="OK",
            headers=[
                *[("Via", v) for v in proxied_inv.get_vias()],
                ("Record-Route", rr_headers[0]),
                ("From", proxied_inv.get_header("From") or ""),
                ("To", f"<sip:3002@127.0.0.1>;tag={callee_tag}"),
                ("Call-ID", call_id),
                ("CSeq", "1 INVITE"),
                ("Contact", f"<sip:3002@127.0.0.1:{callee.port};ob>"),
                ("Content-Type", "application/sdp"),
            ],
            body=answer_sdp,
        )
        callee.send(ok200, self.port)
        c_ok, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.status_code == 200 and m.call_id() == call_id
        )
        self.assertEqual(c_ok.body, answer_sdp)

        # Caller sends end-to-end ACK via Route
        ack = SipMessage(
            is_request=True,
            method="ACK",
            request_uri=f"sip:3002@127.0.0.1:{callee.port};ob",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-ack1"),
                ("Route", rr_headers[0]),
                ("Max-Forwards", "70"),
                ("From", f"<sip:3001@127.0.0.1>;tag={caller_tag}"),
                ("To", f"<sip:3002@127.0.0.1>;tag={callee_tag}"),
                ("Call-ID", call_id),
                ("CSeq", "1 ACK"),
            ],
        )
        caller.send(ack, self.port)
        b_ack, _ = await callee.recv_matching(
            lambda m: m.is_request and m.method == "ACK" and m.call_id() == call_id
        )
        self.assertEqual(b_ack.get_routes(), [])

        # --- In-Dialog re-INVITE (Call Hold: a=sendonly) ---
        hold_sdp = offer_sdp.replace(b"a=sendrecv", b"a=sendonly")
        reinv = SipMessage(
            is_request=True,
            method="INVITE",
            request_uri=f"sip:3002@127.0.0.1:{callee.port};ob",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-reinv2"),
                ("Route", rr_headers[0]),
                ("Max-Forwards", "70"),
                ("From", f"<sip:3001@127.0.0.1>;tag={caller_tag}"),
                ("To", f"<sip:3002@127.0.0.1>;tag={callee_tag}"),
                ("Call-ID", call_id),
                ("CSeq", "2 INVITE"),
                ("Contact", f"<sip:3001@127.0.0.1:{caller.port};ob>"),
                ("Content-Type", "application/sdp"),
            ],
            body=hold_sdp,
        )
        caller.send(reinv, self.port)
        reinv_trying, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.status_code == 100 and m.call_id() == call_id
        )
        self.assertEqual(reinv_trying.get_cseq(), (2, "INVITE"))

        b_reinv, _ = await callee.recv_matching(
            lambda m: m.is_request and m.method == "INVITE" and m.get_cseq() == (2, "INVITE")
        )
        self.assertIn(b"a=sendonly", b_reinv.body)

        hold_ans_sdp = answer_sdp.replace(b"a=sendrecv", b"a=recvonly")
        reinv_ok = SipMessage(
            is_request=False,
            status_code=200,
            reason_phrase="OK",
            headers=[
                *[("Via", v) for v in b_reinv.get_vias()],
                ("From", b_reinv.get_header("From") or ""),
                ("To", b_reinv.get_header("To") or ""),
                ("Call-ID", call_id),
                ("CSeq", "2 INVITE"),
                ("Contact", f"<sip:3002@127.0.0.1:{callee.port};ob>"),
                ("Content-Type", "application/sdp"),
            ],
            body=hold_ans_sdp,
        )
        callee.send(reinv_ok, self.port)
        c_reinv_ok, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.status_code == 200 and m.get_cseq() == (2, "INVITE")
        )
        self.assertIn(b"a=recvonly", c_reinv_ok.body)

        ack2 = SipMessage(
            is_request=True,
            method="ACK",
            request_uri=f"sip:3002@127.0.0.1:{callee.port};ob",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-ack2"),
                ("Route", rr_headers[0]),
                ("Max-Forwards", "70"),
                ("From", f"<sip:3001@127.0.0.1>;tag={caller_tag}"),
                ("To", f"<sip:3002@127.0.0.1>;tag={callee_tag}"),
                ("Call-ID", call_id),
                ("CSeq", "2 ACK"),
            ],
        )
        caller.send(ack2, self.port)
        b_ack2, _ = await callee.recv_matching(
            lambda m: m.is_request and m.method == "ACK" and m.get_cseq() == (2, "ACK")
        )
        self.assertEqual(b_ack2.call_id(), call_id)

        # --- RFC 3428 MESSAGE (UTF-8 Chinese Instant Message) ---
        im_cid = f"im-{secrets.token_hex(6)}"
        im_text = "你好，北邮 VoIP/SIP 音视频实验测试！".encode("utf-8")
        im_req = SipMessage(
            is_request=True,
            method="MESSAGE",
            request_uri=f"sip:3002@127.0.0.1:{self.port}",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-im1"),
                ("Max-Forwards", "70"),
                ("From", "<sip:3001@127.0.0.1>;tag=imft1"),
                ("To", "<sip:3002@127.0.0.1>"),
                ("Call-ID", im_cid),
                ("CSeq", "1 MESSAGE"),
                ("Content-Type", "text/plain; charset=UTF-8"),
            ],
            body=im_text,
        )
        caller.send(im_req, self.port)
        b_im, _ = await callee.recv_matching(
            lambda m: m.is_request and m.method == "MESSAGE" and m.call_id() == im_cid
        )
        self.assertEqual(b_im.body, im_text)

        im_ok = SipMessage(
            is_request=False,
            status_code=200,
            reason_phrase="OK",
            headers=[
                *[("Via", v) for v in b_im.get_vias()],
                ("From", b_im.get_header("From") or ""),
                ("To", (b_im.get_header("To") or "") + ";tag=imtt1"),
                ("Call-ID", im_cid),
                ("CSeq", "1 MESSAGE"),
            ],
        )
        callee.send(im_ok, self.port)
        c_im_ok, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.call_id() == im_cid
        )
        self.assertEqual(c_im_ok.status_code, 200)

        # --- Reverse-Direction BYE (callee hangs up) ---
        bye = SipMessage(
            is_request=True,
            method="BYE",
            request_uri=f"sip:3001@127.0.0.1:{caller.port};ob",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{callee.port};rport;branch=z9hG4bK-bye1"),
                ("Route", rr_headers[0]),
                ("Max-Forwards", "70"),
                ("From", f"<sip:3002@127.0.0.1>;tag={callee_tag}"),
                ("To", f"<sip:3001@127.0.0.1>;tag={caller_tag}"),
                ("Call-ID", call_id),
                ("CSeq", "3 BYE"),
            ],
        )
        callee.send(bye, self.port)
        a_bye, _ = await caller.recv_matching(
            lambda m: m.is_request and m.method == "BYE" and m.call_id() == call_id
        )
        self.assertEqual(a_bye.get_cseq(), (3, "BYE"))

        bye_ok = SipMessage(
            is_request=False,
            status_code=200,
            reason_phrase="OK",
            headers=[
                *[("Via", v) for v in a_bye.get_vias()],
                ("From", a_bye.get_header("From") or ""),
                ("To", a_bye.get_header("To") or ""),
                ("Call-ID", call_id),
                ("CSeq", "3 BYE"),
            ],
        )
        caller.send(bye_ok, self.port)
        b_bye_ok, _ = await callee.recv_matching(
            lambda m: (not m.is_request) and m.get_cseq() == (3, "BYE")
        )
        self.assertEqual(b_bye_ok.status_code, 200)

    # 4. CANCEL flow & 404 Not Found
    async def test_04_cancel_and_not_found(self) -> None:
        caller = await self.make_client()
        callee = await self.make_client()
        await register_client(caller, self.port, "alice", "bupt1234")
        await register_client(callee, self.port, "bob", "bupt1234")

        # 4a. Unregistered target -> 404
        inv_missing = SipMessage(
            is_request=True,
            method="INVITE",
            request_uri=f"sip:nobody@127.0.0.1:{self.port}",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-miss1"),
                ("Max-Forwards", "70"),
                ("From", "<sip:alice@127.0.0.1>;tag=m1"),
                ("To", "<sip:nobody@127.0.0.1>"),
                ("Call-ID", "missing-call-1"),
                ("CSeq", "1 INVITE"),
            ],
        )
        caller.send(inv_missing, self.port)
        r404, _ = await caller.recv_matching(lambda m: m.call_id() == "missing-call-1")
        self.assertEqual(r404.status_code, 404)

        # 4b. INVITE -> 180 -> CANCEL -> 200/487 + hop-by-hop ACK
        cid = f"cancel-{secrets.token_hex(6)}"
        branch = "z9hG4bK-cancel-inv"
        inv = SipMessage(
            is_request=True,
            method="INVITE",
            request_uri=f"sip:bob@127.0.0.1:{self.port}",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch={branch}"),
                ("Max-Forwards", "70"),
                ("From", "<sip:alice@127.0.0.1>;tag=ac1"),
                ("To", "<sip:bob@127.0.0.1>"),
                ("Call-ID", cid),
                ("CSeq", "1 INVITE"),
                ("Contact", f"<sip:alice@127.0.0.1:{caller.port}>"),
            ],
        )
        caller.send(inv, self.port)
        await caller.recv_matching(lambda m: (not m.is_request) and m.status_code == 100 and m.call_id() == cid)
        b_inv, _ = await callee.recv_matching(lambda m: m.is_request and m.method == "INVITE" and m.call_id() == cid)

        # Caller cancels
        cancel_req = SipMessage(
            is_request=True,
            method="CANCEL",
            request_uri=f"sip:bob@127.0.0.1:{self.port}",
            headers=[
                ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch={branch}"),
                ("Max-Forwards", "70"),
                ("From", "<sip:alice@127.0.0.1>;tag=ac1"),
                ("To", "<sip:bob@127.0.0.1>"),
                ("Call-ID", cid),
                ("CSeq", "1 CANCEL"),
            ],
        )
        caller.send(cancel_req, self.port)

        c_cancel_ok, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.get_cseq() == (1, "CANCEL") and m.call_id() == cid
        )
        self.assertEqual(c_cancel_ok.status_code, 200)

        # A local 100 does not mean the callee received INVITE yet.
        with self.assertRaises(asyncio.TimeoutError):
            await callee.recv_matching(lambda m: m.method == "CANCEL", timeout=0.1)
        callee.send(build_response(b_inv, 180, to_tag="bc1"), self.port)
        b_cancel, _ = await callee.recv_matching(
            lambda m: m.is_request and m.method == "CANCEL" and m.call_id() == cid
        )
        # Drop the first downstream CANCEL. Timer E must retry the same transaction.
        retried, _ = await callee.recv_matching(lambda m: m.method == "CANCEL", timeout=1.2)
        self.assertEqual(retried.serialize(), b_cancel.serialize())
        # Callee replies 200 OK to CANCEL and 487 to INVITE
        callee.send(
            SipMessage(
                is_request=False,
                status_code=200,
                reason_phrase="OK",
                headers=[
                    ("Via", b_cancel.get_vias()[0]),
                    ("From", b_cancel.get_header("From") or ""),
                    ("To", (b_cancel.get_header("To") or "") + ";tag=bc1"),
                    ("Call-ID", cid),
                    ("CSeq", "1 CANCEL"),
                ],
            ),
            self.port,
        )
        callee.send(
            SipMessage(
                is_request=False,
                status_code=487,
                reason_phrase="Request Terminated",
                headers=[
                    *[("Via", v) for v in b_inv.get_vias()],
                    ("From", b_inv.get_header("From") or ""),
                    ("To", (b_inv.get_header("To") or "") + ";tag=bc1"),
                    ("Call-ID", cid),
                    ("CSeq", "1 INVITE"),
                ],
            ),
            self.port,
        )
        # Proxy must send hop-by-hop ACK to callee AND forward 487 to caller
        b_ack, _ = await callee.recv_matching(
            lambda m: m.is_request and m.method == "ACK" and m.call_id() == cid
        )
        self.assertEqual(b_ack.get_cseq(), (1, "ACK"))
        c_487, _ = await caller.recv_matching(
            lambda m: (not m.is_request) and m.status_code == 487 and m.call_id() == cid
        )
        self.assertEqual(c_487.status_code, 487)

    # 5. IVR 12345 call -> 200 OK with SDP + real RTP packets received -> BYE -> 200 OK
    async def test_05_ivr_12345_sdp_rtp_and_bye(self) -> None:
        caller = await self.make_client()
        rtp_rx = MockRtpReceiver(self.loop)
        await rtp_rx.start()
        try:
            cid = f"ivr-{secrets.token_hex(6)}"
            # Offer both audio + video (to verify RFC 3264 video port=0 rejection!)
            sdp_offer = (
                "v=0\r\n"
                "o=3001 2001 2001 IN IP4 127.0.0.1\r\n"
                "s=Call to BUPT IVR 12345\r\n"
                "c=IN IP4 127.0.0.1\r\n"
                "t=0 0\r\n"
                f"m=audio {rtp_rx.port} RTP/AVP 0 8 101\r\n"
                "a=rtpmap:0 PCMU/8000\r\n"
                "a=rtpmap:8 PCMA/8000\r\n"
                "a=rtpmap:101 telephone-event/8000\r\n"
                "a=sendrecv\r\n"
                "m=video 52000 RTP/AVP 96\r\n"
                "a=rtpmap:96 H264/90000\r\n"
                "a=sendrecv\r\n"
            ).encode("utf-8")

            inv = SipMessage(
                is_request=True,
                method="INVITE",
                request_uri=f"sip:12345@127.0.0.1:{self.port}",
                headers=[
                    ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-ivr1"),
                    ("Max-Forwards", "70"),
                    ("From", "<sip:3001@127.0.0.1>;tag=ivrfrom1"),
                    ("To", f"<sip:12345@127.0.0.1:{self.port}>"),
                    ("Call-ID", cid),
                    ("CSeq", "1 INVITE"),
                    ("Contact", f"<sip:3001@127.0.0.1:{caller.port}>"),
                    ("Content-Type", "application/sdp"),
                ],
                body=sdp_offer,
            )
            caller.send(inv, self.port)

            r100, _ = await caller.recv_matching(
                lambda m: (not m.is_request) and m.status_code == 100 and m.call_id() == cid
            )
            self.assertEqual(r100.status_code, 100)

            r180, _ = await caller.recv_matching(
                lambda m: (not m.is_request) and m.status_code == 180 and m.call_id() == cid
            )
            self.assertEqual(r180.status_code, 180)

            r200, _ = await caller.recv_matching(
                lambda m: (not m.is_request) and m.status_code == 200 and m.call_id() == cid
            )
            self.assertEqual(r200.get_header("Content-Type"), "application/sdp")
            parsed_ans = parse_sdp(r200.body)
            self.assertEqual(len(parsed_ans.media), 2)
            self.assertEqual(parsed_ans.media[0].media_type, "audio")
            self.assertGreater(parsed_ans.media[0].port, 0)
            self.assertIn("0", parsed_ans.media[0].formats)
            self.assertEqual(parsed_ans.media[1].media_type, "video")
            self.assertEqual(parsed_ans.media[1].port, 0)

            ivr_rtp_port = parsed_ans.media[0].port

            # Send ACK
            to_hdr = r200.get_header("To") or ""
            ack = SipMessage(
                is_request=True,
                method="ACK",
                request_uri=f"sip:12345@127.0.0.1:{self.port}",
                headers=[
                    ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-ivrack"),
                    ("Max-Forwards", "70"),
                    ("From", "<sip:3001@127.0.0.1>;tag=ivrfrom1"),
                    ("To", to_hdr),
                    ("Call-ID", cid),
                    ("CSeq", "1 ACK"),
                ],
            )
            caller.send(ack, self.port)

            # Receive real RTP packets from IVR 12345
            pkts = await rtp_rx.wait_for_packets(5, timeout=2.0)
            self.assertGreaterEqual(len(pkts), 5, "Expected >=5 RTP packets from IVR 12345")

            seqs: List[int] = []
            timestamps: List[int] = []
            for raw_pkt, src in pkts[:5]:
                self.assertEqual(src[1], ivr_rtp_port)
                self.assertEqual(len(raw_pkt), 172)  # 12B RTP header + 160B PCMU
                v_p_x_cc, m_pt, seq, ts, _ssrc = struct.unpack("!BBHII", raw_pkt[:12])
                self.assertEqual((v_p_x_cc >> 6) & 0x03, 2)
                self.assertEqual(m_pt & 0x7F, 0)  # PCMU PT=0
                seqs.append(seq)
                timestamps.append(ts)

            # Verify monotonic RTP seq (+1) and timestamp (+160)
            for i in range(1, len(seqs)):
                self.assertEqual((seqs[i] - seqs[i - 1]) & 0xFFFF, 1)
                self.assertEqual((timestamps[i] - timestamps[i - 1]) & 0xFFFFFFFF, 160)

            # Send a caller RTP packet back to IVR and confirm symmetric RTP reception
            assert rtp_rx.transport is not None
            test_rtp = struct.pack("!BBHII", 0x80, 0x00, 1, 160, 0x12345678) + bytes([0xAA] * 160)
            rtp_rx.transport.sendto(test_rtp, ("127.0.0.1", ivr_rtp_port))
            await asyncio.sleep(0.05)
            self.assertGreaterEqual(self.server.ivr_sessions[cid].rx_packets, 1)

            # Verify the actual echo after the chime, including non-20 ms input,
            # a CSRC, an extension and padding. Only the sample bytes may return.
            await rtp_rx.wait_for_packets(82)
            for seq, byte in [(2, 0xD5), (3, 0xC0)]:
                payload = struct.pack("!BBHIIIHHI", 0xB1, 0, seq, 80 * seq, 0x12345678,
                                      0x02222222, 0xBEDE, 1, 0)
                payload += bytes([byte]) * 80 + bytes([0, 0, 0, 4])
                rtp_rx.transport.sendto(payload, ("127.0.0.1", ivr_rtp_port))
            start = len(rtp_rx.packets)
            echoed = await rtp_rx.wait_for_packets(start + 8)
            self.assertIn(bytes([0xD5]) * 80 + bytes([0xC0]) * 80,
                          [pkt[12:] for pkt, _ in echoed[start:]])

            # Hangup via BYE -> 200 OK
            bye = SipMessage(
                is_request=True,
                method="BYE",
                request_uri=f"sip:12345@127.0.0.1:{self.port}",
                headers=[
                    ("Via", f"SIP/2.0/UDP 127.0.0.1:{caller.port};rport;branch=z9hG4bK-ivrbye"),
                    ("Max-Forwards", "70"),
                    ("From", "<sip:3001@127.0.0.1>;tag=ivrfrom1"),
                    ("To", to_hdr),
                    ("Call-ID", cid),
                    ("CSeq", "2 BYE"),
                ],
            )
            caller.send(bye, self.port)
            bye_ok, _ = await caller.recv_matching(
                lambda m: (not m.is_request) and m.get_cseq() == (2, "BYE") and m.call_id() == cid
            )
            self.assertEqual(bye_ok.status_code, 200)
            self.assertNotIn(cid, self.server.ivr_sessions)
        finally:
            rtp_rx.close()

    # 6. Unsupported presence methods + TCP Transport + Unregister
    async def test_06_presence_tcp_unregister_and_logs(self) -> None:
        uac = await self.make_client()

        for method in ("SUBSCRIBE", "NOTIFY", "PUBLISH"):
            cid = f"pres-{method}-{secrets.token_hex(4)}"
            req = SipMessage(
                is_request=True,
                method=method,
                request_uri=f"sip:3002@127.0.0.1:{self.port}",
                headers=[
                    ("Via", f"SIP/2.0/UDP 127.0.0.1:{uac.port};rport;branch=z9hG4bK-{method}"),
                    ("Max-Forwards", "70"),
                    ("From", "<sip:3001@127.0.0.1>;tag=p1"),
                    ("To", "<sip:3002@127.0.0.1>"),
                    ("Call-ID", cid),
                    ("CSeq", f"1 {method}"),
                    ("Event", "presence"),
                    ("Expires", "300"),
                ],
            )
            uac.send(req, self.port)
            resp, _ = await uac.recv_matching(lambda m: m.call_id() == cid)
            self.assertEqual(resp.status_code, 405)
            self.assertNotIn(method, resp.get_header("Allow").split(", "))
            self.assertIsNone(resp.get_header("SIP-ETag"))

        # Verify TCP SIP transport (REGISTER -> 401 -> REGISTER -> 200 OK)
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            local_port = writer.get_extra_info("sockname")[1]
            cid = f"tcp-reg-{secrets.token_hex(4)}"
            ruri = f"sip:127.0.0.1:{self.port};transport=tcp"
            reg1 = SipMessage(
                is_request=True,
                method="REGISTER",
                request_uri=ruri,
                headers=[
                    ("Via", f"SIP/2.0/TCP 127.0.0.1:{local_port};rport;branch=z9hG4bK-tcp1"),
                    ("Max-Forwards", "70"),
                    ("From", "<sip:3003@127.0.0.1>;tag=tcpft"),
                    ("To", "<sip:3003@127.0.0.1>"),
                    ("Call-ID", cid),
                    ("CSeq", "1 REGISTER"),
                    ("Contact", f"<sip:3003@127.0.0.1:{local_port};transport=tcp>"),
                ],
            )
            writer.write(reg1.serialize())
            await writer.drain()
            raw401 = await asyncio.wait_for(reader.read(4096), timeout=2.0)
            msg401 = SipMessage.parse(raw401)
            self.assertIsNotNone(msg401)
            assert msg401 is not None
            self.assertEqual(msg401.status_code, 401)

            _, p = parse_auth_header(msg401.get_header("WWW-Authenticate") or "")
            digest = compute_digest_response(
                "3003", p["realm"], "bupt3003", "REGISTER", ruri, p["nonce"]
            )
            reg2 = SipMessage(
                is_request=True,
                method="REGISTER",
                request_uri=ruri,
                headers=[
                    ("Via", f"SIP/2.0/TCP 127.0.0.1:{local_port};rport;branch=z9hG4bK-tcp2"),
                    ("Max-Forwards", "70"),
                    ("From", "<sip:3003@127.0.0.1>;tag=tcpft"),
                    ("To", "<sip:3003@127.0.0.1>"),
                    ("Call-ID", cid),
                    ("CSeq", "2 REGISTER"),
                    ("Contact", f"<sip:3003@127.0.0.1:{local_port};transport=tcp>"),
                    (
                        "Authorization",
                        f'Digest username="3003", realm="{p["realm"]}", nonce="{p["nonce"]}", '
                        f'uri="{ruri}", response="{digest}", algorithm=MD5',
                    ),
                ],
            )
            writer.write(reg2.serialize())
            await writer.drain()
            raw200 = await asyncio.wait_for(reader.read(4096), timeout=2.0)
            msg200 = SipMessage.parse(raw200)
            self.assertIsNotNone(msg200)
            assert msg200 is not None
            self.assertEqual(msg200.status_code, 200)
            self.assertEqual(self.server.registrations["3003"].transport, "TCP")
        finally:
            writer.close()
            await writer.wait_closed()

        # Verify Unregistration (Expires: 0) removes binding
        await register_client(uac, self.port, "3001", "bupt3001", expires=300)
        self.assertIn("3001", self.server.registrations)
        _, unreg_resp, _ = await register_client(
            uac, self.port, "3001", "bupt3001", expires=0
        )
        self.assertEqual(unreg_resp.status_code, 200)
        self.assertNotIn("3001", self.server.registrations)

        # Verify log file was populated
        self.assertTrue(os.path.exists(self.log_file))
        with open(self.log_file, "r", encoding="utf-8") as f:
            log_content = f.read()
        self.assertIn("BUPT SIP Server started", log_content)


    def request(self, client, method="INVITE", target="12345", body=b""):
        cid = secrets.token_hex(8)
        return SipMessage(
            is_request=True, method=method,
            request_uri=f"sip:{target}@127.0.0.1:{self.port}",
            headers=[("Via", f"SIP/2.0/UDP 127.0.0.1:{client.port};rport;branch=z9hG4bK-{cid}"),
                     ("From", "<sip:3001@127.0.0.1>;tag=owner1"),
                     ("To", f"<sip:{target}@127.0.0.1>"),
                     ("Call-ID", cid), ("CSeq", f"1 {method}"),
                     ("Content-Type", "application/sdp" if body else "text/plain")],
            body=body)

    async def test_registration_ownership_and_contact_specific_expiry(self):
        a, b = await self.make_client(), await self.make_client()
        _, rejected, _ = await register_client(a, self.port, "3001", "bupt3001", to_user="3002")
        self.assertEqual(rejected.status_code, 403)
        self.assertFalse(self.server.registrations)
        await register_client(a, self.port, "3001", "bupt3001")
        await register_client(b, self.port, "3001", "bupt3001")
        _, result, _ = await register_client(a, self.port, "3001", "bupt3001", expires=0)
        self.assertIn(f":{b.port};ob", result.get_header("Contact"))
        self.assertEqual(self.server.registrations["3001"].source_port, b.port)

    async def test_ivr_declines_unoffered_codec_or_media(self):
        a = await self.make_client()
        for media in ("audio 6000 RTP/AVP 111", "video 6000 RTP/AVP 97",
                      "audio 0 RTP/AVP 0", "audio 6000 RTP/SAVP 0"):
            req = self.request(a, body=f"v=0\r\nc=IN IP4 127.0.0.1\r\nm={media}\r\n".encode())
            a.send(req, self.port)
            resp, _ = await a.recv()
            self.assertEqual(resp.status_code, 488, media)
        self.assertFalse(self.server.ivr_sessions)
        self.assertFalse(self.server.ivr_pending)

    def test_ivr_respects_offered_g711_order(self):
        for formats, expected in (("8 0", 8), ("0 8", 0)):
            offer = parse_sdp(f"v=0\r\nc=IN IP4 127.0.0.1\r\nm=audio 4000 RTP/AVP {formats}\r\n".encode())
            _, pt, _, _ = build_ivr_sdp_answer("127.0.0.1", 5000, offer, 18)
            self.assertEqual(pt, expected)

    def test_ivr_answer_order_and_media_direction(self):
        for sent, expected in (("sendonly", "recvonly"), ("recvonly", "sendonly"),
                               ("inactive", "inactive"), ("sendrecv", "sendrecv")):
            offer = parse_sdp(("v=0\r\nc=IN IP4 127.0.0.1\r\nm=video 4002 RTP/AVP 97\r\n"
                               f"m=audio 4000 RTP/AVP 8\r\na={sent}\r\n"
                               "m=audio 0 RTP/AVP 0\r\n").encode())
            sdp, pt, addr, direction = build_ivr_sdp_answer("127.0.0.1", 5000, offer, 17, version=4)
            self.assertIn(b"o=bupt-ivr 17 4 ", sdp)
            self.assertEqual([(m.media_type, m.port) for m in parse_sdp(sdp).media],
                             [("video", 0), ("audio", 5000), ("audio", 0)])
            self.assertEqual((pt, addr, direction), (8, ("127.0.0.1", 4000), expected))

    async def test_retransmit_ringing_answer_and_ack_stop(self):
        a = await self.make_client()
        req = self.request(a, body=b"v=0\r\nc=IN IP4 127.0.0.1\r\nm=audio 4000 RTP/AVP 8\r\n")
        a.send(req, self.port)
        self.assertEqual((await a.recv())[0].status_code, 100)
        ringing = (await a.recv())[0]
        a.send(req, self.port)
        self.assertEqual((await a.recv())[0].serialize(), ringing.serialize())
        answer = (await a.recv())[0]
        self.assertEqual(answer.status_code, 200)
        # Drop the first 200 and verify the automatic UAS retry.
        self.assertEqual((await a.recv(timeout=1.5))[0].serialize(), answer.serialize())
        a.send(req, self.port)
        self.assertEqual((await a.recv())[0].serialize(), answer.serialize())
        self.assertEqual(self.server.stats["ivr_calls"], 1)
        req.method = "ACK"
        req.set_header("CSeq", "1 ACK")
        req.set_header("To", answer.get_header("To"))
        a.send(req, self.port)
        await asyncio.sleep(0.05)
        sess = self.server.ivr_sessions[req.call_id()]
        self.assertTrue(sess.confirmed)
        self.assertIsNone(sess.answer_retry)
        req.method = "INVITE"
        req.set_header("CSeq", "2 INVITE")
        req.set_header("Via", req.get_vias()[0] + "second")
        req.body = b"v=0\r\nc=IN IP4 127.0.0.1\r\nm=audio 4000 RTP/AVP 0\r\na=sendonly\r\n"
        a.send(req, self.port)
        changed = (await a.recv())[0]
        self.assertIn(b"a=recvonly", changed.body)
        self.assertIn(f"o=bupt-ivr {sess.sdp_session_id} 2 ".encode(), changed.body)
        self.assertEqual(sess.payload_type, 0)
        self.assertEqual(sess.direction, "recvonly")

    async def test_ivr_cancel_before_answer(self):
        a = await self.make_client()
        self.cfg.ivr_ring_ms = 1000
        inv = self.request(a, body=b"v=0\r\nc=IN IP4 127.0.0.1\r\nm=audio 4000 RTP/AVP 0\r\n")
        a.send(inv, self.port)
        await a.recv_matching(lambda m: m.status_code == 180)
        cancel = inv.clone()
        cancel.method = "CANCEL"
        cancel.set_header("CSeq", "1 CANCEL")
        cancel.body = b""
        a.send(cancel, self.port)
        ok, _ = await a.recv_matching(lambda m: m.get_cseq()[1] == "CANCEL")
        ended, _ = await a.recv_matching(lambda m: m.status_code == 487)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.get_header("To"), ended.get_header("To"))
        self.assertFalse(self.server.ivr_sessions)
        self.assertFalse(self.server.ivr_pending)

    async def test_proxy_retries_and_replays_final_response(self):
        a, b = await self.make_client(), await self.make_client()
        await register_client(b, self.port, "3002", "bupt3002")
        msg = self.request(a, "MESSAGE", "3002", "接收确认".encode())
        a.send(msg, self.port)
        first = (await b.recv())[0]
        retry = (await b.recv(timeout=1.5))[0]
        self.assertEqual(first.serialize(), retry.serialize())
        b.send(build_response(first, 200, to_tag="receiver"), self.port)
        ok = (await a.recv())[0]
        a.send(msg, self.port)
        self.assertEqual(ok.serialize(), (await a.recv())[0].serialize())
        self.assertEqual(self.server.stats["messages_proxied"], 1)

    async def test_non_success_invite_response_retries_until_matching_ack(self):
        caller = await self.make_client()
        msg = self.request(caller, "INVITE", "unavailable")
        caller.send(msg, self.port)
        first = (await caller.recv())[0]
        self.assertEqual(first.status_code, 404)
        self.assertEqual((await caller.recv(1.5))[0].serialize(), first.serialize())
        ack = msg.clone()
        ack.method = "ACK"
        ack.set_header("CSeq", "1 ACK")
        ack.set_header("To", first.get_header("To"))
        caller.send(ack, self.port)
        await asyncio.sleep(0.06)
        self.assertFalse(self.server._awaiting_ack)
        with self.assertRaises(asyncio.TimeoutError):
            await caller.recv(1.05)

    async def test_tcp_bind_failure_releases_udp_and_aborts_start(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocked:
            blocked.bind(("127.0.0.1", 0))
            blocked.listen()
            other = BuptSipServer(ServerConfig(host="127.0.0.1", port=blocked.getsockname()[1]))
            with self.assertRaises(OSError):
                await other.start()
            await asyncio.sleep(0)
            self.assertIsNone(other.udp_transport)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
                udp.bind(blocked.getsockname())
            await other.stop()

    async def test_ivr_capabilities_and_proxy_hop_limit(self):
        caller, peer = await self.make_client(), await self.make_client()
        await register_client(peer, self.port, "3002", "bupt3002")
        for method, code in [("OPTIONS", 200), ("MESSAGE", 405)]:
            req = self.request(caller, method)
            caller.send(req, self.port)
            response, _ = await caller.recv_matching(lambda r: r.call_id() == req.call_id())
            self.assertEqual(response.status_code, code)
            allow = response.get_header("Allow").split(", ")
            self.assertIn("INVITE", allow)
            self.assertNotIn("MESSAGE", allow)
            self.assertNotIn("REFER", allow)
            self.assertNotIn("timer", response.get_header("Supported") or "")
        for value, code in [("0", 483), ("256", 400), ("oops", 400), ("-1", 400)]:
            req = self.request(caller, "OPTIONS", "3002")
            req.set_header("Max-Forwards", value)
            caller.send(req, self.port)
            response, _ = await caller.recv_matching(lambda r: r.call_id() == req.call_id())
            self.assertEqual(response.status_code, code)
        req = self.request(caller, "OPTIONS", "3002")
        req.set_header("Max-Forwards", "1")
        caller.send(req, self.port)
        forwarded, _ = await peer.recv_matching(lambda r: r.call_id() == req.call_id())
        self.assertEqual(forwarded.get_header("Max-Forwards"), "0")

    async def test_options_waits_for_matching_final_response(self):
        a = await self.make_client()
        await register_client(a, self.port, "3001", "bupt3001")
        await asyncio.sleep(0.04)
        binding = self.server.registrations["3001"]
        binding.last_options_ok = 0.0
        self.server.send_options_ping(binding)
        req = (await a.recv())[0]
        a.send(build_response(req, 100), self.port)
        wrong = build_response(req, 200)
        wrong.set_header("CSeq", "700 OPTIONS")
        a.send(wrong, self.port)
        await asyncio.sleep(0.04)
        self.assertEqual(binding.last_options_ok, 0)
        a.send(build_response(req, 200), self.port)
        await asyncio.sleep(0.04)
        self.assertGreater(binding.last_options_ok, 0)

    async def test_tcp_split_and_coalesced_messages_without_rport(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            def message(seq):
                return (f"OPTIONS sip:127.0.0.1:{self.port} SIP/2.0\r\n"
                        f"Via: SIP/2.0/TCP 127.0.0.1:5099;branch=z9hG4bK-{seq}\r\n"
                        "From: <sip:3001@127.0.0.1>;tag=from\r\nTo: <sip:127.0.0.1>\r\n"
                        f"Call-ID: test-tcp-{seq}\r\nCSeq: {seq} OPTIONS\r\nl: 0\r\n\r\n").encode()
            batch = message(1) + message(2)
            writer.write(batch[:19])
            await writer.drain()
            writer.write(batch[19:])
            await writer.drain()
            for n in (1, 2):
                response = SipMessage.parse(await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2))
                self.assertEqual(response.get_cseq(), (n, "OPTIONS"))
                self.assertEqual(response.status_code, 200)
        finally:
            writer.close()
            await writer.wait_closed()

    async def test_wildcard_advertised_ip_and_lan_filter(self):
        self.assertFalse(_is_usable_lan_ipv4("127.0.0.1"))
        self.assertFalse(_is_usable_lan_ipv4("169.254.12.34"))
        self.assertFalse(_is_usable_lan_ipv4("198.18.0.1"))
        self.assertFalse(_is_usable_lan_ipv4("198.19.255.254"))
        self.assertTrue(_is_usable_lan_ipv4("10.29.65.235"))
        self.assertTrue(_is_usable_lan_ipv4("192.168.1.20"))
        dual = BuptSipServer(ServerConfig(host="0.0.0.0", port=5060, advertised_ip="10.29.65.235"))
        self.assertEqual(dual.advertised_ip_for("127.0.0.1"), "127.0.0.1")
        self.assertEqual(dual.advertised_ip_for("10.29.65.99"), "10.29.65.235")
        self.assertTrue(dual.is_local_uri("sip:3002@127.0.0.1:5060"))
        self.assertTrue(dual.is_local_uri("sip:3002@10.29.65.235:5060"))
        for ext in ("3001", "3002", "3003", "3004", "3005", "3006"):
            self.assertEqual(dual.config.accounts.get(ext), f"bupt{ext}")
        teammate = await self.make_client()
        _, ok_resp, _ = await register_client(teammate, self.port, "3004", "bupt3004")
        self.assertEqual(ok_resp.status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
