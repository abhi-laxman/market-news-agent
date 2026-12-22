import argparse
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

from market_news_agent.dataclasses import BotRuntimeConfig, NewsScraperConfig
from market_news_agent.features.news_bot import (
    collect_news,
    load_feeds_from_yaml,
    save_to_csv,
)
from market_news_agent.paths import DEFAULT_NEWS_OUTPUT_CSV, DEFAULT_NEWS_RSS_YAML


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Hybrid AI + Quant Intraday Trading Bot")
    parser.add_argument(
        "--runtime-config",
        type=Path,
        default=Path("configs/runtime.yaml"),
        help="Path to runtime YAML config (mode, key_env, tickers, bar_minutes, interval_seconds)",
    )
    parser.add_argument(
        "--news-config",
        type=Path,
        default=Path("configs/news_config.yaml"),
        help="Path to NEWS YAML config",
    )
    # parser.add_argument(
    #     "--risk-config",
    #     type=Path,
    #     default=Path("configs/risk_limits.yaml"),
    #     help="Path to risk limits YAML config",
    # )
    # parser.add_argument(
    #     "--models-config",
    #     type=Path,
    #     default=Path("configs/models.yaml"),
    #     help="Path to LLM models YAML config",
    # )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single cycle and exit",
    )
    parser.add_argument(
        "--confirm-live",
        action="store_true",
        help="Required safety flag when YAML mode is set to live",
    )
    return parser.parse_args()


def load_bot_runtime_config(path: Path = Path("runtime.yaml")) -> BotRuntimeConfig:
    if not path.exists():
        raise FileNotFoundError(f"Runtime YAML config not found: {path}")

    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    if not isinstance(raw, dict):
        raise ValueError(f"Expected top-level mapping in {path}")

    mode = str(raw.get("mode", "dry-run")).strip().lower()
    if mode not in ("dry-run", "paper", "live"):
        raise ValueError(f"Invalid mode in {path}: {mode}")

    key_env = str(raw.get("key_env", "test")).strip().lower()
    if key_env not in ("live", "dev", "test"):
        raise ValueError(f"Invalid key_env in {path}: {key_env}")

    single_run = int(raw.get("single_run", True))

    return BotRuntimeConfig(
        mode=mode, key_env=key_env, single_run=single_run, save_to_csv=raw.get("save_to_csv", True)
    )


def load_news_config(path: Path = Path("configs/news_config.yaml")) -> NewsScraperConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    return NewsScraperConfig(**raw["news_scraper"])


def main() -> None:
    args = parse_args()
    runtime_cfg = load_bot_runtime_config(args.runtime_config)

    os.environ["APP_ENV"] = runtime_cfg.key_env
    load_dotenv(f".env.{runtime_cfg.key_env}")

    news_cfg = load_news_config(args.news_config)

    feeds, invalid, paid = load_feeds_from_yaml(DEFAULT_NEWS_RSS_YAML)
    if not feeds:
        print(f"No feed URLs found in {DEFAULT_NEWS_RSS_YAML}.")
        return

    articles = collect_news(feeds, invalid, paid, news_cfg)

    if runtime_cfg.save_to_csv:
        save_to_csv(articles, DEFAULT_NEWS_OUTPUT_CSV)
        print(f"Saved {len(articles)} articles to {DEFAULT_NEWS_OUTPUT_CSV}.")

    # Trandform news to structured articles


if __name__ == "__main__":
    main()
