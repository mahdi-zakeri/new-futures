"""Public vs private Ourbit clients. Signing lives only in rest.py."""

from app.ourbit.rest import OurbitClient, OurbitDeniedError, OurbitHttpError, mask_key

PublicOurbitClient = OurbitClient
PrivateOurbitClient = OurbitClient

__all__ = [
    "OurbitClient",
    "PublicOurbitClient",
    "PrivateOurbitClient",
    "OurbitDeniedError",
    "OurbitHttpError",
    "mask_key",
]
