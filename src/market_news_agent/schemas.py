# from dataclasses import Field
from typing import Literal

from pydantic import BaseModel, Field, field_validator

TAG = Literal[
    "earnings",
    "guidance",
    "filing",
    "rumor",
    "merger_acquisition",
    "analyst_rating",
    "regulatory",
    "legal",
    "product",
    "management",
    "insider_trade",
    "dividend_buyback",
    "capital_raise",
    "partnership",
    "other",
]
MACRO = Literal[
    "interest_rates",
    "inflation",
    "employment",
    "gdp",
    "tariffs_trade",
    "oil_energy",
    "currency",
    "geopolitics",
    "fiscal_policy",
    "credit",
]

GICS_SECTORS = Literal[
    "Energy",
    "Materials",
    "Industrials",
    "Consumer Discretionary",
    "Consumer Staples",
    "Health Care",
    "Financials",
    "Information Technology",
    "Communication Services",
    "Utilities",
    "Real Estate",
]


class CompanyArticleSchema(BaseModel):
    name: str = Field(default="")
    ticker: str = Field(default="")
    summary: str = Field(default="")
    key_points: list[str] = []
    sentiment: float = Field(ge=-1.0, le=1.0, default=0.0)
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    tags: list[TAG] = []
    macros: list[MACRO] = []
    sector: GICS_SECTORS = ""
    lookup_keys: list[str] = []  # e.g. "NVDA Q3 FY27 earnings"
    related_companies: list[str] = []  # tickers: peers, suppliers, customers
    models_used: dict[str, str] = Field(default_factory=dict)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, v: str) -> str:
        return v.strip().upper()


class MarketSummary(BaseModel):
    companies: list[CompanyArticleSchema] = []
    sector: GICS_SECTORS | None = None
    market_sentiment: float = Field(ge=-1.0, le=1.0, default=0.0)
    market_summary: str = Field(default="")
    models_used: dict[str, str] = Field(default_factory=dict)
