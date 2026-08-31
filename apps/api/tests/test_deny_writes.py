import pytest

from app.config import Settings
from app.ourbit.rest import OurbitClient, OurbitDeniedError, WRITE_DENIED


@pytest.mark.asyncio
async def test_write_endpoints_hard_denied():
    client = OurbitClient(Settings())
    with pytest.raises(OurbitDeniedError, match="never sends"):
        await client.public_get("/api/v1/private/order/submit")
    with pytest.raises(OurbitDeniedError):
        await client.private_get("/api/v1/private/order/cancel")
    with pytest.raises(OurbitDeniedError):
        await client.private_get("/api/v1/private/position/change_leverage")
    assert "trading" in WRITE_DENIED.lower()
    await client.aclose()
