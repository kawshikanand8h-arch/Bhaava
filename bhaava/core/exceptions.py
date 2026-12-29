class PlanError(ValueError):
    """A local preflight failure with a fixed, user-facing message."""


class InvalidAudio(Exception):
    pass


def safe_failure(exc: Exception) -> str:
    """Allowlist error categories only. Provider bodies can contain credentials."""
    if isinstance(exc, InvalidAudio):
        return "invalid audio"
    if isinstance(exc, TimeoutError):
        return "timeout; check usage before retrying"
    if isinstance(exc, PermissionError):
        return "authentication denied"
    return {
        401: "authentication denied",
        403: "authentication denied",
        402: "quota exhausted",
        429: "rate limited",
    }.get(getattr(exc, "status_code", None), "provider failure")
