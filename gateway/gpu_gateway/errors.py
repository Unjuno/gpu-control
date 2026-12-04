"""Shared Gateway application error contract."""


class GatewayError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, *, headers=None,
                 required_scope: str | None = None):
        self.code, self.message, self.status = code, message, status
        self.headers = dict(headers or {})
        self.required_scope = required_scope
        super().__init__(message)
