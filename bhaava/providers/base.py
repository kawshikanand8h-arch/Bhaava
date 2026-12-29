from typing import Protocol

from pydantic import SecretStr

from bhaava.core.schemas import GenerationRequest, ProviderCapabilities, VoiceDirection


class Provider(Protocol):
    capabilities: ProviderCapabilities

    def resolve(self, intention: str, slot: int) -> VoiceDirection:
        """Return the effective control after all provider-specific normalization."""
        ...

    async def synthesize(self, request: GenerationRequest, key: SecretStr | None) -> bytes:
        """One cancellable attempt, no retries. Only dialogue.text may be spoken."""
        ...
