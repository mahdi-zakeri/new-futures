"""Run ingest without HTTP. APP_ROLE=worker."""

import asyncio
import logging

from app.config import get_settings
from app.ourbit.rest import OurbitClient
from app.workers.ingest import IngestWorker


async def main() -> None:
    logging.basicConfig(level="INFO")
    settings = get_settings()
    client = OurbitClient(settings)
    worker = IngestWorker(settings, client)
    try:
        await worker.run()
    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
