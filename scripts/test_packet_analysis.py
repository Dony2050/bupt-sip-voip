"""Small deterministic parser inputs only. These are never written to any capture."""
import struct
import tempfile
import unittest
from pathlib import Path

from analyze_pcaps import digest, match_stats
from lab_packets import (Binding, Packet, Stream, correlate, negotiated, parse_sdp, reassemble,
                         rtcp_blocks, rtp_header, sip_message, stun_message)


class AnalysisTests(unittest.TestCase):
    def test_leg_and_method(self):
        base = dict(transport="UDP", src="a", dst="proxy", callId="x", cseq=8, method="INVITE",
                    branch="one", status=0, frame=1, us=1500, toTag="")
        records = [base, dict(base, src="proxy", dst="b", branch="two", frame=2, us=1800),
                   dict(base, src="proxy", dst="a", method="CANCEL", status=200, frame=3, us=2000),
                   dict(base, src="b", dst="proxy", branch="two", status=200, frame=4, us=2300),
                   dict(base, src="proxy", dst="a", status=200, frame=5, us=3100)]
        correlate(records)
        self.assertNotIn("requestFrame", records[2])
        self.assertEqual((records[3]["requestFrame"], records[4]["requestFrame"]), (2, 1))
        self.assertAlmostEqual(records[4]["elapsedMs"], 1.6)

    def test_split_and_coalesced_tcp(self):
        body = "内容".encode()
        message = (b"MESSAGE sip:x@demo SIP/2.0\r\nVia: SIP/2.0/TCP a;branch=lab\r\n"
                   b"i: call\r\nCSeq: 1 MESSAGE\r\nl: 6\r\n\r\n" + body)
        items = [Packet(i, i, "a", "b", data, "TCP", "1", (0xfffffff0 + offset) % 2**32)
                 for i, (offset, data) in enumerate([(0, message[:24]), (0, message[:24]),
                                                     (18, message[18:] + message)], 1)]
        frames = list(reassemble(items))
        self.assertEqual([p.frame for p in frames], [3, 3])
        self.assertEqual(sip_message(frames[0])["callId"], "call")
        self.assertNotIn("内容", str(sip_message(frames[0])))
        with self.assertRaises(ValueError):
            list(reassemble(items[:1]))

    def test_dynamic_pt_and_candidates(self):
        a = parse_sdp("c=IN IP4 192.0.2.1\nm=audio 4000 RTP/AVP 96 107\na=rtpmap:96 opus/48000/2\n"
                      "a=rtpmap:107 speex/16000\na=candidate:1 1 UDP 100 192.0.2.3 5000 typ relay\n")
        b = parse_sdp("m=audio 4002 RTP/AVP 105\nc=IN IP4 192.0.2.2\na=rtpmap:105 opus/48000/2\n")
        records = [dict(method="INVITE", status=0, frame=1, sdp=a),
                   dict(method="INVITE", status=200, frame=3, requestFrame=1, sdp=b, callId="c")]
        table = negotiated(records)
        self.assertEqual(table["192.0.2.3:5000", "192.0.2.2:4002"][0].mapping, {105: "opus/48000/2"})
        self.assertEqual(table["192.0.2.2:4002", "192.0.2.1:4000"][0].mapping, {96: "opus/48000/2"})
        b[0]["rtpmap"][105] = "PCMU/8000"
        with self.assertRaises(ValueError):
            negotiated(records)

    def test_sequence_wrap_gap_duplicate_and_jitter(self):
        s = Stream("a", "b", "c", "audio", 123)
        binding = Binding("c", "audio", 1, 2, {8: "PCMA/8000", 101: "telephone-event/8000"}, [123])
        for n, seq in enumerate([65535, 0, 2, 1, 2, 4, 5]):
            packet = Packet(n + 3, 20000*n, "a", "b", b"")
            header = (101 if n > 4 else 8, False, seq, (0xffffff60 + 160*n) % 2**32, 123, b"\x05\x80\x00\xff")
            s.add(packet, header, binding)
        info = s.summary()
        self.assertEqual((info["internalGaps"], info["duplicates"], info["reordered"]), (1, 1, 1))
        self.assertEqual(info["finalJitterMs"], 0)
        self.assertEqual(info["gapIntervals"][0]["fromSeq"], 3)
        self.assertEqual(info["events"][0]["digit"], "5")

    def test_rtcp_signed_loss_and_rtp_extension(self):
        msg = struct.pack("!BBH7I", 0x81, 201, 7, 1, 2, 0x02ffffff, 9, 44, 0, 0)
        block = list(rtcp_blocks(Packet(1, 0, "a", "b", msg)))[0]
        self.assertEqual(block["reports"][0]["cumulativeLost"], -1)
        self.assertEqual(block["reports"][0]["fraction256"], 2)
        head = struct.pack("!BBHIIIHHI", 0xb1, 0x88, 4, 5, 6, 7, 0xbede, 1, 0)
        self.assertEqual(rtp_header(head + b"\x0a\x0b\x00\x02"), (8, True, 4, 5, 6, b"\x0a\x0b"))
        with self.assertRaises(ValueError):
            rtp_header(head + b"\x00")

    def test_stun_binding_attribute(self):
        d = struct.pack("!HHI12sHHHHI", 0x101, 12, 0x2112a442, b"a"*12, 0x20, 8, 1,
                        5432 ^ 0x2112, 0xc0000201 ^ 0x2112a442)
        decoded = stun_message(Packet(6, 5, "a", "b", d))
        self.assertEqual(decoded["xorMapped"], "192.0.2.1:5432")
        self.assertFalse(decoded["legacy"])

    def test_manifest_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d, "unit.txt")
            file.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                digest(file, "0"*64)
            with self.assertRaises(ValueError):
                match_stats({"streams": []}, [])


if __name__ == "__main__":
    unittest.main()
