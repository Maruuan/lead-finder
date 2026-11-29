from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from src.budget import Budget, SubRun
from src.config import RunInput
from src.detect import contacts_from_profile, detect_language, detect_region, find_emails, flag_countries, tld_country
from src.filters import LeadFilters, precheck
from src.normalize import normalize_username, to_post, to_profile
from tests.fakes import raw_post, raw_profile


class TestNormalize:
    @pytest.mark.parametrize(
        ("raw", "want"),
        [
            ("@Acme.Bakery", "acme.bakery"),
            ("https://www.instagram.com/acme_bakery/", "acme_bakery"),
            ("https://instagram.com/acme?igsh=abc", "acme"),
            ("https://www.instagram.com/p/ABC123/", None),
            ("explore", None),
            ("bad name!", None),
            ("x" * 31, None),
        ],
    )
    def test_usernames(self, raw: str, want: str | None) -> None:
        assert normalize_username(raw) == want

    def test_hidden_likes_become_none_not_zero(self) -> None:
        p = to_post(raw_post("1", likes=-1))
        assert p is not None and p.likes is None
        assert to_post({**raw_post("2"), "likesCount": None}).likes is None  # type: ignore[union-attr]
        assert to_post(raw_post("3", likes=0)).likes == 0  # type: ignore[union-attr]

    def test_post_types_and_media(self) -> None:
        reel = to_post(raw_post("r", type_="Video", product="clips", plays=900))
        vid = to_post(raw_post("v", type_="Video", product="feed", plays=0))
        car = to_post(raw_post("c", type_="Sidecar"))
        img = to_post(raw_post("i"))
        assert reel and reel.type == "reel" and reel.views == 900 and [m.kind for m in reel.media] == ["video", "image"]
        assert vid and vid.type == "video" and vid.views == 0  # a real 0 stays 0
        assert car and car.type == "carousel" and len(car.media) == 3
        assert img and img.type == "image" and img.views is None and len(img.media) == 1

    def test_view_count_fallbacks(self) -> None:
        raw = {**raw_post("x", type_="Video", product="clips"), "videoPlayCount": None, "igPlayCount": 55}
        assert to_post(raw).views == 55  # type: ignore[union-attr]

    def test_profile(self) -> None:
        p = to_profile(raw_profile("Acme", related=["b", "@C", "https://instagram.com/p/x/"], external="https://acme.de"))
        assert p and p.username == "acme" and p.related_usernames == ["b", "c"]
        assert p.external_urls == ["https://acme.de"] and p.latest_posts and len(p.latest_posts) == 12
        assert to_profile({"error": "not_found", "username": "ghost"}) is None
        assert to_profile(raw_profile("x", with_posts=False)).latest_posts is None  # type: ignore[union-attr]


class TestDetect:
    def test_emails_and_phones_from_bio(self) -> None:
        p = to_profile(raw_profile("a", bio="Orders: hello@acme-bakery.ae 📞 +971 50 123 4567 logo.png@2x"))
        assert p
        c = contacts_from_profile(p)
        assert c.email == "hello@acme-bakery.ae" and c.phone == "+971501234567"
        assert c.sources == ["email:bio", "phone:bio"]
        assert find_emails("img@2x.png and a@b.co") == ["a@b.co"]

    def test_region_signals(self) -> None:
        p = to_profile(raw_profile("a", bio="Best cakes in Dubai 🇦🇪 call +971501234567", external="https://acme.ae/menu"))
        assert p
        r = detect_region(p, ["Dubai", "Abu Dhabi", "AE"])
        assert r.region == "AE"
        assert "Dubai" in r.keyword_hits and "AE" in r.keyword_hits and "Abu Dhabi" not in r.keyword_hits
        assert any(x.startswith("region:phone_code") for x in r.reasons)
        assert "region:url_tld:.ae" in r.reasons and "region:flag_emoji:AE" in r.reasons

    def test_generic_cctlds_ignored(self) -> None:
        assert tld_country("https://acme.io") is None and tld_country("shop.co.uk") == "GB" and tld_country("x.de") == "DE"
        assert flag_countries("🇩🇪🇫🇷 x") == ["DE", "FR"]

    def test_keyword_word_boundaries(self) -> None:
        p = to_profile(raw_profile("a", bio="Romantic dinners"))
        assert p and detect_region(p, ["Rome"]).keyword_hits == []

    def test_language(self) -> None:
        p = to_profile(raw_profile("a", bio="Wir backen jeden Morgen frisches Brot und Kuchen in Berlin"))
        assert p
        p.latest_posts = []
        assert detect_language(p)[0] == "de"
        p.bio = "hi"
        assert detect_language(p) == (None, [])


class TestFilters:
    def test_precheck(self) -> None:
        f = LeadFilters(business_only=True, min_followers=1000, max_followers=10_000, active_within_days=30)
        ok = to_profile(raw_profile("a"))
        assert ok and precheck(ok, f) is None
        assert precheck(to_profile(raw_profile("b", private=True)), f) == "private"  # type: ignore[arg-type]
        assert precheck(to_profile(raw_profile("c", business=False)), f) == "not_business"  # type: ignore[arg-type]
        assert precheck(to_profile(raw_profile("d", followers=10)), f) == "followers_below_min"  # type: ignore[arg-type]
        assert precheck(to_profile(raw_profile("e", followers=99_999)), f) == "followers_above_max"  # type: ignore[arg-type]
        assert precheck(to_profile(raw_profile("g", posts_days_ago=90)), f) == "inactive"  # type: ignore[arg-type]
        assert precheck(to_profile(raw_profile("h", with_posts=False)), f) is None  # type: ignore[arg-type]  # unknown -> enrich later

    def test_pinned_old_post_does_not_count_as_activity(self) -> None:
        p = to_profile(raw_profile("a", posts_days_ago=100))
        assert p and p.latest_posts
        p.latest_posts[0].is_pinned = True
        p.latest_posts[0].timestamp = datetime.now(UTC) - timedelta(days=1)
        p.latest_posts[1].timestamp = datetime.now(UTC) - timedelta(days=100)
        p.latest_posts = p.latest_posts[:2]
        assert precheck(p, LeadFilters(business_only=False, active_within_days=30)) == "inactive"


class TestBudget:
    def test_affordable_items_respects_safety_margin(self) -> None:
        b = Budget(max_usd=1.0, memory_mb=0)
        assert b.affordable_items(0.01) == 90  # 10% safety margin
        assert b.affordable_items(0.01, wanted=20) == 20
        b.record(SubRun("x", None, 0, 0.85, "SUCCEEDED"))
        assert b.affordable_items(0.01) == 5
        assert b.affordable_items(0.01, fixed_usd=0.05) == 0


class TestInput:
    def test_defaults_and_normalization(self) -> None:
        i = RunInput.model_validate({"mode": "find_leads", "seedUsername": "@Acme", "excludeUsernames": ["B", "b", "x!"], "hashtags": ["#cake"]})
        assert i.seed_username == "acme" and i.exclude_usernames == ["b"] and i.hashtags == ["cake"]
        assert i.download_media is False and i.business_only is True
        assert RunInput.model_validate({"mode": "analyze_account", "seedUsername": "a"}).download_media is True

    @pytest.mark.parametrize(
        "bad",
        [
            {"mode": "find_leads"},
            {"mode": "enrich_leads"},
            {"mode": "analyze_account", "seedUsername": "https://instagram.com/p/xyz/"},
            {"mode": "find_leads", "seedUsername": "a", "minFollowers": 10, "maxFollowers": 5},
            {"mode": "nope", "seedUsername": "a"},
        ],
    )
    def test_invalid(self, bad: dict[str, object]) -> None:
        with pytest.raises(ValidationError):
            RunInput.model_validate(bad)
