"""Shared Gateway application error contract."""


class GatewayError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, *, headers=None):
        self.code, self.message, self.status = code, message, status
        self.headers = dict(headers or {})
        super().__init__(message)
