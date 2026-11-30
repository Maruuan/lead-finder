"""All ORM models. Importing this package registers every table on Base.metadata."""

from app.db.models.analysis import PostAnalysis, PostScore, PromptVersion, Report
from app.db.models.auth import Session, User
from app.db.models.base import Base
from app.db.models.instagram import Account, MediaAsset, Post
from app.db.models.leads import Lead, LeadEvent, LeadSearch, LeadSearchResult
from app.db.models.ops import ApiUsage, Job, SerpCache, Setting

__all__ = [
    "Account",
    "ApiUsage",
    "Base",
    "Job",
    "Lead",
    "LeadEvent",
    "LeadSearch",
    "LeadSearchResult",
    "MediaAsset",
    "Post",
    "PostAnalysis",
    "PostScore",
    "PromptVersion",
    "Report",
    "SerpCache",
    "Session",
    "Setting",
    "User",
]
