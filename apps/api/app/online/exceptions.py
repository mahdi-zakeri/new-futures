"""Denied online fetch. Caller must fall back to cache or skip — never retry around the policy."""


class OnlineDeniedError(RuntimeError):
    def __init__(self, code: str, message: str, *, feature: str = "", details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.feature = feature
        self.details = details or {}
        self.retryable = False
