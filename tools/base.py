"""Tool architecture — see docs/ARCHITECTURE.md section J.

Every tool declares its own risk tier. The agent loop (not the tool) decides
whether that tier is allowed to auto-execute — Phase 1 only wires up LOW.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Optional


class RiskTier(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ToolResult:
    output: Any
    error: Optional[str] = None


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    risk_tier: RiskTier  # static default, used when risk_tier_fn is absent
    handler: Callable[[dict], ToolResult]
    risk_tier_fn: Optional[Callable[[dict], RiskTier]] = None  # e.g. overwrite vs. new-file

    def get_risk_tier(self, input: dict) -> RiskTier:
        return self.risk_tier_fn(input) if self.risk_tier_fn else self.risk_tier

    def to_anthropic_schema(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}
