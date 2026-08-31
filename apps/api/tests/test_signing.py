from __future__ import annotations

import hashlib
import hmac

from app.ourbit.signing import contract_sign, sorted_query_string, spot_v3_sign


def test_contract_sign_matches_hmac_definition():
    sig = contract_sign("key", "secret", "1700000000000", "symbol=BTC_USDT")
    assert sig == hmac.new(b"secret", b"key1700000000000symbol=BTC_USDT", hashlib.sha256).hexdigest()
    assert sig == sig.lower()


def test_sorted_query_omits_nulls_and_sorts():
    qs = sorted_query_string({"b": "2", "a": "1", "c": None})
    assert qs == "a=1&b=2"


def test_spot_v3_sign_lowercase():
    s = spot_v3_sign("45d0b3c26f2644f19bfb98b07741b2f5", "symbol=BTCUSDT&timestamp=1")
    assert s.islower()
    assert len(s) == 64
