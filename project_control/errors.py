"""Errors and assertions shared by the trusted Project Checks control flow."""


class Rejected(ValueError):
    """A bounded request, source, container, or report violated its contract."""


def require(value, code):
    if not value:
        raise Rejected(code)
