"""Model provider seam — see docs/ARCHITECTURE.md section V.

Deliberately thin: Phase 1 has exactly one implementation (AnthropicProvider).
The point isn't abstraction for its own sake, it's that adding a second
provider later means a new adapter file, not touching the agent loop.
"""
from typing import Protocol


class ModelProvider(Protocol):
    def complete(self, *, model: str, system: list[dict], messages: list[dict], tools: list[dict] | None = None):
        """Returns the provider's native response object (e.g. anthropic.types.Message)."""
        ...
