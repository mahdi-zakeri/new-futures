"""Central online-data policy. All live fetches must go through authorize()."""

from app.online.exceptions import OnlineDeniedError
from app.online.gate import authorize, note_response
from app.online.policy import snapshot
from app.online.scope import online_scope

__all__ = ["OnlineDeniedError", "authorize", "note_response", "online_scope", "snapshot"]
