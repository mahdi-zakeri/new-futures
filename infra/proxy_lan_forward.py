"""Host-network TCP forwarder: Docker → host.docker.internal:18071 → 127.0.0.1:20171.

Hiddify/Nekobox mixed HTTP proxy listens on loopback only. Containers cannot use 127.0.0.1.
"""

from __future__ import annotations

import asyncio
import os

LISTEN_HOST = os.environ.get("FORWARD_LISTEN_HOST", "0.0.0.0")
LISTEN_PORT = int(os.environ.get("FORWARD_LISTEN_PORT", "18071"))
TARGET_HOST = os.environ.get("FORWARD_TARGET_HOST", "127.0.0.1")
TARGET_PORT = int(os.environ.get("FORWARD_TARGET_PORT", "20171"))


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
        pass
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass


async def _handle(client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
    try:
        target_r, target_w = await asyncio.open_connection(TARGET_HOST, TARGET_PORT)
    except OSError:
        client_w.close()
        await client_w.wait_closed()
        return
    await asyncio.gather(_pipe(client_r, target_w), _pipe(target_r, client_w))


async def main() -> None:
    server = await asyncio.start_server(_handle, LISTEN_HOST, LISTEN_PORT)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
