"""Actor input (mirrors .actor/input_schema.json) with validation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

from src.filters import LeadFilters
from src.normalize import normalize_username

Mode = Literal["analyze_account", "find_leads", "enrich_leads"]


class RunInput(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")

    mode: Mode = "analyze_account"
    seed_username: str | None = None
    usernames: list[str] = Field(default_factory=list)
    exclude_usernames: list[str] = Field(default_factory=list)
    niche_keywords: list[str] = Field(default_factory=list)
    hashtags: list[str] = Field(default_factory=list)
    region_keywords: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    business_only: bool = True
    min_followers: int | None = Field(default=1000, ge=0)
    max_followers: int | None = Field(default=None, ge=0)
    active_within_days: int | None = Field(default=60, ge=1)
    require_contact: bool = False
    scan_website_for_contacts: bool = True
    max_posts_per_account: int = Field(default=30, ge=1, le=200)
    max_leads: int = Field(default=100, ge=1, le=1000)
    related_depth: int = Field(default=1, ge=0, le=2)
    search_limit_per_keyword: int = Field(default=30, ge=1, le=250)
    posts_per_hashtag: int = Field(default=40, ge=1, le=500)
    download_media: bool | None = None
    max_budget_usd: float = Field(default=2.0, gt=0)
    pricing_tier: Literal["FREE", "BRONZE", "SILVER", "GOLD", "PLATINUM", "DIAMOND"] = "FREE"

    @field_validator("seed_username")
    @classmethod
    def _seed(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        u = normalize_username(v)
        if u is None:
            raise ValueError(f"not a valid Instagram username: {v!r}")
        return u

    @field_validator("usernames", "exclude_usernames")
    @classmethod
    def _names(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for x in v:
            u = normalize_username(x)
            if u and u not in out:
                out.append(u)
        return out

    @field_validator("hashtags", "niche_keywords", "region_keywords", "languages")
    @classmethod
    def _strip(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(x.strip().lstrip("#") for x in v if x and x.strip()))

    @model_validator(mode="after")
    def _check(self) -> RunInput:
        if self.mode in ("analyze_account", "find_leads") and not self.seed_username:
            raise ValueError(f"seedUsername is required for mode {self.mode}")
        if self.mode == "enrich_leads" and not self.usernames:
            raise ValueError("usernames is required for mode enrich_leads")
        if self.max_followers is not None and self.min_followers is not None and self.max_followers < self.min_followers:
            raise ValueError("maxFollowers must be >= minFollowers")
        if self.download_media is None:
            self.download_media = self.mode == "analyze_account"
        return self

    def filters(self) -> LeadFilters:
        return LeadFilters(
            business_only=self.business_only,
            min_followers=self.min_followers,
            max_followers=self.max_followers,
            active_within_days=self.active_within_days,
            languages=self.languages,
            region_keywords=self.region_keywords,
            require_contact=self.require_contact,
        )
