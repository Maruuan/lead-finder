from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from src import contacts
from src.budget import Budget, BudgetExceeded
from src.detect import detect, detect_language, phone_country, tld_country
from src.filters import skip_reason
from src.models import ActorInput, Profile, normalize_username
from src.normalize import count, to_post, to_profile


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("@Some.Brand ", "some.brand"),
        ("https://www.instagram.com/some.brand/?hl=en", "some.brand"),
        ("instagram.com/some_brand", "some_brand"),
        ("m.instagram.com/x.y/", "x.y"),
    ],
)
def test_normalize_username(raw: str, expected: str) -> None:
    assert normalize_username(raw) == expected


def test_input_requirements_per_mode() -> None:
    with pytest.raises(ValidationError):
        ActorInput.model_validate({"mode": "analyze_account"})
    with pytest.raises(ValidationError):
        ActorInput.model_validate({"mode": "enrich_leads"})
    with pytest.raises(ValidationError):
        ActorInput.model_validate(
            {"mode": "find_leads", "minFollowers": 10, "maxFollowers": 5, "seedUsername": "a"}
        )
    # find_leads without a seed is fine when keywords or hashtags are given
    ActorInput.model_validate({"mode": "find_leads", "hashtags": ["#Coffee"]})


def test_input_normalization_and_media_default() -> None:
    a = ActorInput.model_validate(
        {
            "mode": "enrich_leads",
            "usernames": ["@A", "a", "https://instagram.com/b/"],
            "hashtags": ["#Tag", "tag"],
        }
    )
    assert a.usernames == ["a", "b"] and a.hashtags == ["tag"]
    assert not a.should_download_media
    b = ActorInput.model_validate({"mode": "analyze_account", "seedUsername": "x"})
    assert b.should_download_media
    c = ActorInput.model_validate(
        {"mode": "analyze_account", "seedUsername": "x", "downloadMedia": False}
    )
    assert not c.should_download_media
    d = ActorInput.model_validate(
        {"mode": "enrich_leads", "usernames": ["x"], "downloadMedia": True}
    )
    assert not d.should_download_media  # never for light modes


def test_hidden_and_invalid_counts_become_none() -> None:
    assert (
        count(-1) is None and count(None) is None and count("abc") is None and count(True) is None
    )
    assert count(0) == 0 and count("12") == 12


def test_post_mapping() -> None:
    reel = to_post(
        {
            "id": "1",
            "shortCode": "A",
            "type": "Video",
            "productType": "clips",
            "videoUrl": "v",
            "displayUrl": "d",
            "likesCount": -1,
            "videoPlayCount": 50,
            "timestamp": "2026-11-01T10:00:00.000Z",
            "caption": "hi #Tag",
        }
    )
    assert reel and reel.type == "reel" and reel.likes is None and reel.views == 50
    assert reel.hashtags == ["tag"] and [m.kind for m in reel.media] == ["video", "image"]
    assert reel.timestamp == datetime(2026, 11, 1, 10, tzinfo=UTC)
    car = to_post(
        {
            "id": "2",
            "shortCode": "B",
            "type": "Sidecar",
            "childPosts": [{"displayUrl": "a"}, {"videoUrl": "b"}],
        }
    )
    assert (
        car
        and car.type == "carousel"
        and [(m.kind, m.slide_index) for m in car.media] == [("image", 0), ("video", 1)]
    )
    img = to_post({"id": "3", "shortCode": "C", "type": "Image", "videoViewCount": 99})
    assert img and img.views is None  # views only apply to videos
    assert to_post({"type": "Image"}) is None


def test_profile_mapping() -> None:
    p = to_profile(
        {
            "username": "Brand",
            "id": "9",
            "followersCount": 10,
            "private": False,
            "businessAddress": {"street_address": "1 Road", "city_name": "Dubai"},
            "relatedProfiles": [{"username": "Other"}],
            "externalUrls": [{"url": "https://x.example"}],
        }
    )
    assert p and p.username == "brand" and p.business_address == "1 Road, Dubai"
    assert p.related_usernames == ["other"] and p.external_urls == ["https://x.example"]


def test_region_and_language_detection() -> None:
    assert tld_country("https://shop.example.ae/x") == "AE" and tld_country("https://a.io") is None
    assert tld_country("brand.co.uk") == "GB"
    assert (
        phone_country("+971 4 555 0101") == ("971", "AE") and phone_country("04 555 0101") is None
    )
    assert detect_language(["Café de especialidad en el centro de Madrid con los amigos"]) == "es"
    assert detect_language(["قهوة مختصة في دبي كل يوم"]) == "ar"
    assert detect_language(["☕☕"]) is None

    p = Profile(
        "x",
        None,
        None,
        "Roastery in Dubai Marina",
        100,
        1,
        1,
        True,
        False,
        False,
        None,
        "https://x.ae",
        phone="+971 4 1",
    )
    d = detect(p, ["dubai"], ["en"])
    assert d.region_matched and d.region == "AE"
    assert (
        "region.bio:dubai" in d.reasons
        and "region.tld:ae" in d.reasons
        and "region.phone:+971" in d.reasons
    )
    by_code = detect(
        Profile("y", None, None, "no city here", 1, 1, 1, True, False, False, None, "https://y.ae"),
        ["AE"],
        [],
    )
    assert by_code.region_matched


def test_contacts_from_text_and_html() -> None:
    c = contacts.Contacts()
    contacts.from_text("Orders: Hello@Shop.example · +971 50 123 4567 · logo@2x.png", "bio", c)
    assert c.emails == ["hello@shop.example"] and c.phones == ["+971501234567"]
    assert c.reasons == ["contact.email:bio", "contact.phone:bio"]
    h = contacts.Contacts()
    contacts.from_html(
        '<a href="mailto:info@cafe.example?subject=x">Mail</a><a href="tel:+34 600 111 222">'
        "</a><p>sales&#64;cafe.example</p><p>noreply@example.com</p>",
        "website",
        h,
    )
    assert h.emails == ["info@cafe.example", "sales@cafe.example"] and h.phones == ["+34600111222"]
    links = contacts.contact_page_links(
        '<a href="/about-us">About</a><a href="/contact">Get in touch</a><a href="https://other.example/contact">x</a>',
        "https://cafe.example/",
    )
    assert links == ["https://cafe.example/contact", "https://cafe.example/about-us"]


def _profile(**kw: object) -> Profile:
    base: dict[str, object] = dict(
        username="x",
        ig_id=None,
        full_name=None,
        bio=None,
        followers=1000,
        following=1,
        posts_count=1,
        is_business=True,
        is_private=False,
        is_verified=False,
        category=None,
        external_url=None,
    )
    base.update(kw)
    return Profile(**base)  # type: ignore[arg-type]


def test_filters() -> None:
    inp = ActorInput.model_validate(
        {
            "mode": "enrich_leads",
            "usernames": ["x"],
            "minFollowers": 500,
            "maxFollowers": 5000,
            "requireContact": True,
        }
    )
    assert skip_reason(_profile(is_private=True), inp) == "private"
    assert skip_reason(_profile(is_business=None), inp) == "not_business"
    assert skip_reason(_profile(followers=10), inp) == "below_min_followers"
    assert skip_reason(_profile(followers=10_000), inp) == "above_max_followers"
    assert skip_reason(_profile(), inp, has_contact=False) == "no_contact"
    assert skip_reason(_profile(), inp, has_contact=True) is None
    assert skip_reason(_profile(error="not_found"), inp) == "error:not_found"


def test_budget() -> None:
    b = Budget(cap_usd=Decimal("0.05"))
    assert b.estimate("apify/instagram-profile-scraper", {"profile": 10}) == Decimal("0.026")
    assert b.affordable_count("apify/instagram-profile-scraper", {"profile": 1}) == 19
    b.reserve("apify/instagram-profile-scraper", {"profile": 10})
    b.record("apify/instagram-profile-scraper", {"profile": 10}, 0.023, "run1")
    assert b.spent_usd == Decimal("0.023") and b.calls[0]["actualKnown"]
    with pytest.raises(BudgetExceeded):
        b.reserve("apify/instagram-profile-scraper", {"profile": 20})
