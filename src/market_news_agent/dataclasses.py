from dataclasses import dataclass


@dataclass(frozen=True)
class BotRuntimeConfig:
    mode: str = "dry-run"
    key_env: str = "test"
    single_run: bool = False
    save_to_csv: bool = True


@dataclass(frozen=True)
class NewsScraperConfig:
    fetch_full_story: bool = True
    request_timeout: int = 15
    polite_wait_seconds: int = 1
    sec_min_interval_seconds: int = 0.2
    default_min_interval_seconds: int | None = None


@dataclass(frozen=True)
class SECAgentConfig:
    name: str = ""
    email: str = ""


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    temperature: float = 0.0
    reasoning_effort: str | None = None
    timeout_seconds: int = 25
    max_retries: int = 1
