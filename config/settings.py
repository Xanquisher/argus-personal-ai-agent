"""Loads config/default.yaml + .env into a single typed Settings object."""
from pathlib import Path

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = PROJECT_ROOT / "config" / "default.yaml"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")

    autonomy_level: int = 1
    planning_provider: str = "anthropic"
    planning_model: str = "claude-haiku-4-5"
    prompt_caching: bool = True
    classification_provider: str = "groq"
    classification_model: str = "llama-3.1-8b-instant"
    confirmation_high_risk_default: bool = True
    max_steps_per_task: int = 12
    max_seconds_per_task: int = 300
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "07:00"
    folder_aliases: dict[str, str] = Field(default_factory=dict)
    monitored_topics: list[str] = Field(default_factory=list)

    @classmethod
    def load(cls) -> "Settings":
        yaml_data = {}
        if CONFIG_FILE.exists():
            raw = yaml.safe_load(CONFIG_FILE.read_text()) or {}
            model_cfg = raw.get("model", {})
            yaml_data = {
                "autonomy_level": raw.get("autonomy_level", 1),
                "planning_provider": model_cfg.get("planning_provider", "anthropic"),
                "planning_model": model_cfg.get("planning_model", "claude-haiku-4-5"),
                "prompt_caching": model_cfg.get("prompt_caching", True),
                "classification_provider": model_cfg.get("classification_provider", "groq"),
                "classification_model": model_cfg.get(
                    "classification_model", "llama-3.1-8b-instant"
                ),
                "confirmation_high_risk_default": raw.get("confirmation", {}).get(
                    "high_risk_default", True
                ),
                "max_steps_per_task": raw.get("budgets", {}).get("max_steps_per_task", 12),
                "max_seconds_per_task": raw.get("budgets", {}).get("max_seconds_per_task", 300),
                "quiet_hours_start": raw.get("quiet_hours", {}).get("start", "22:00"),
                "quiet_hours_end": raw.get("quiet_hours", {}).get("end", "07:00"),
                "folder_aliases": raw.get("folder_aliases") or {},
                "monitored_topics": raw.get("monitored_topics") or [],
            }
        return cls(**yaml_data)
