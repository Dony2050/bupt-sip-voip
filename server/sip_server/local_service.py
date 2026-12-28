"""Private, loopback-only SIP service owned by one desktop client."""
import asyncio
import errno
import sys

from bupt_sip_server import BuptSipServer, ServerConfig, DEFAULT_SIP_PORT


async def run():
    # Bind UDP and TCP before reporting readiness. Never borrow or stop another
    # application's listener, even if it happens to be using the typical SIP port.
    # A free ephemeral UDP port can already be in use by TCP.
    for attempt in range(6):
        port = DEFAULT_SIP_PORT if not attempt else 0
        server = BuptSipServer(ServerConfig(host="127.0.0.1", advertised_ip="127.0.0.1",
                                           port=port, log_level="WARNING"))
        try:
            await server.start()
            break
        except OSError as exc:
            if attempt == 5 or exc.errno not in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
                raise
    try:
        print(f"READY {server.bound_port}", flush=True)
        # QProcess keeps the write end open. EOF also covers a crashed GUI.
        await asyncio.to_thread(sys.stdin.buffer.read, 1)
    finally:
        await server.stop()


if __name__ == "__main__":
    asyncio.run(run())
