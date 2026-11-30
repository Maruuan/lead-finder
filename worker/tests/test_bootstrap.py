"""Integration: first-boot admin creation and default settings (needs PostgreSQL)."""

from sqlalchemy import select, update

from app.auth.passwords import verify_password
from app.bootstrap import DEFAULT_SETTINGS, ensure_admin_user, seed_default_settings
from app.db import session_scope
from app.db.models import Setting, User


def test_admin_created_once_with_printed_password(clean_db: str) -> None:
    announced: list[tuple[str, str]] = []

    with session_scope() as s:
        assert ensure_admin_user(s, "admin", lambda u, p: announced.append((u, p)))
    with session_scope() as s:
        assert not ensure_admin_user(s, "admin", lambda u, p: announced.append((u, p)))

    assert len(announced) == 1, "password must be announced exactly once"
    username, password = announced[0]
    assert username == "admin" and len(password) == 24

    with session_scope() as s:
        user = s.scalars(select(User)).one()
    assert user.must_change_password
    assert user.password_hash != password
    assert verify_password(user.password_hash, password)


def test_no_admin_created_when_any_user_exists(clean_db: str) -> None:
    with session_scope() as s:
        s.add(User(username="someone", password_hash="x"))
    with session_scope() as s:
        assert not ensure_admin_user(s, "admin", lambda u, p: None)
        assert s.scalar(select(User.username)) == "someone"


def test_settings_seeded_without_overwriting(clean_db: str) -> None:
    with session_scope() as s:
        assert seed_default_settings(s) == len(DEFAULT_SETTINGS)
    with session_scope() as s:
        s.execute(update(Setting).where(Setting.key == "cache_window_days").values(value=14))
    with session_scope() as s:
        assert seed_default_settings(s) == 0
        assert s.get(Setting, "cache_window_days").value == 14  # type: ignore[union-attr]


def test_updated_at_trigger(clean_db: str) -> None:
    with session_scope() as s:
        s.add(User(username="t", password_hash="x"))
    with session_scope() as s:
        before = s.scalars(select(User)).one().updated_at
    with session_scope() as s:
        s.execute(update(User).values(password_hash="y"))
    with session_scope() as s:
        assert s.scalars(select(User)).one().updated_at > before
