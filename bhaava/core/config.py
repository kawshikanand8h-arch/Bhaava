import os
from ipaddress import ip_address
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr

ROOT = Path(__file__).resolve().parents[2]


def safe_bind(address: str | None) -> bool:
    """Only allow credentials or archive settings on an explicitly loopback server."""
    if not any(os.getenv(name, "").strip() for name in ("SARVAM_API_KEY", "BHAAVA_ARCHIVE", "BHAAVA_RECORDING_SOURCE")):
        return True
    if address == "localhost":
        return True
    try:
        return ip_address(address).is_loopback
    except ValueError:
        return False


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)
    api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    timeout_seconds: float = Field(default=15, gt=0, le=120, allow_inf_nan=False)
    call_budget: int = Field(default=0, ge=0, le=2, strict=True)

    @classmethod
    def from_env(cls, budget: int | None = None) -> "Settings":
        return cls(
            api_key=os.getenv("SARVAM_API_KEY", "").strip() or None,
            timeout_seconds=os.getenv("BHAAVA_TIMEOUT_SECONDS", "15"),
            call_budget=int(os.getenv("BHAAVA_CALL_BUDGET", "0")) if budget is None else budget,
        )
