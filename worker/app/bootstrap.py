"""First-boot setup: schema migrations, the admin user, default settings.

Runs only in worker-api, so exactly one process can create the admin user and
print its password (DECISIONS D-07).
"""

import logging
import sys
from collections.abc import Callable
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth.passwords import generate_password, hash_password
from app.db.models import Setting, User

log = logging.getLogger(__name__)

# Defaults agreed in Phase 0 (DECISIONS D-17..D-21). Inserted only when the key is
# missing, so values changed in Settings are never overwritten.
DEFAULT_SETTINGS: dict[str, Any] = {
    "cache_window_days": 7,
    "scoring.weights": {"engagement": 0.5, "views": 0.3, "conversation": 0.2},
    "budget.per_job_usd": 2.0,
    "budget.monthly_usd": 30.0,
    "budget.confirm_threshold_usd": 0.5,
    "models.post_analysis": {"provider": "gemini", "model": "gemini-3.5-flash-lite"},
    "models.report": {"provider": "anthropic", "model": "claude-sonnet-5-5"},
    "models.lead_qualification": {"provider": "anthropic", "model": "claude-haiku-5-5"},
    "analysis.send_native_video": False,
    "serp.provider": "serper",
    "apify.plan": "starter",
    "retention.lead_contact_days": 180,
    "branding": {
        "company_name": "",
        "logo_path": None,
        "primary_color": "#111827",
        "accent_color": "#2563eb",
    },
    "agency.profile": {
        "services": [],
        "target_niches": [],
        "target_regions": [],
        "ideal_followers_min": None,
        "ideal_followers_max": None,
        "notes": "",
    },
}


def run_migrations(alembic_ini: str = "alembic.ini") -> None:
    command.upgrade(Config(alembic_ini), "head")


def seed_default_settings(session: Session) -> int:
    stmt = (
        insert(Setting)
        .values([{"key": k, "value": v} for k, v in DEFAULT_SETTINGS.items()])
        .on_conflict_do_nothing(index_elements=["key"])
        .returning(Setting.key)
    )
    return len(session.execute(stmt).all())


def ensure_admin_user(
    session: Session,
    username: str,
    announce: Callable[[str, str], None] | None = None,
) -> bool:
    """Create the admin user if no user exists. Returns True if it was created.

    The generated password is passed to `announce` exactly once and never logged
    through the normal (structured) logger or stored in plain text.
    """
    if session.scalar(select(func.count()).select_from(User)):
        return False

    password = generate_password()
    stmt = (
        insert(User)
        .values(username=username, password_hash=hash_password(password), must_change_password=True)
        .on_conflict_do_nothing(index_elements=["username"])
        .returning(User.id)
    )
    created = session.execute(stmt).first() is not None
    if created:
        (announce or print_admin_banner)(username, password)
    return created


def print_admin_banner(username: str, password: str) -> None:
    # Written straight to stdout (not via logging) so the redaction and JSON
    # formatting can't mangle it. Printed once, on first boot only.
    line = "=" * 64
    sys.stdout.write(
        f"\n{line}\n"
        "  IG Lead Finder: admin account created (shown only once)\n"
        f"  username: {username}\n"
        f"  password: {password}\n"
        "  You will be asked to change it after your first login.\n"
        f"{line}\n\n"
    )
    sys.stdout.flush()
