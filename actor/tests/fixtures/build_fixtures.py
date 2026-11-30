"""Generates the offline fixtures (shapes follow the official actors' dataset
schemas; all accounts and values are fictional). Run: python tests/fixtures/build_fixtures.py
"""

import json
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

OUT = Path(__file__).parent
NOW = datetime(2026, 11, 28, 12, tzinfo=UTC)


def ts(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat().replace("+00:00", ".000Z")


def post(owner: str, n: int, kind: str = "Image", days: float = 2, likes: int = 120, **extra):
    base = {
        "id": f"{zlib.crc32(owner.encode()) % 10**9}{n:03d}",
        "shortCode": f"{owner[:4].upper()}{n:04d}",
        "type": kind,
        "caption": extra.pop("caption", f"New menu item #{n} at {owner} #coffee #dubai"),
        "timestamp": ts(days),
        "likesCount": likes,
        "commentsCount": 12,
        "ownerUsername": owner,
        "displayUrl": f"https://cdn.example.invalid/{owner}/{n}.jpg",
        "hashtags": ["coffee", "dubai"],
        "locationName": extra.pop("location", None),
        "isPinned": extra.pop("pinned", False),
    }
    if kind == "Video":
        base.update(
            videoUrl=f"https://cdn.example.invalid/{owner}/{n}.mp4",
            videoDuration=21.5,
            productType="clips",
            videoPlayCount=extra.pop("plays", 5400),
            videoViewCount=None,
        )
    if kind == "Sidecar":
        base["childPosts"] = [
            {"type": "Image", "displayUrl": f"https://cdn.example.invalid/{owner}/{n}-{i}.jpg"}
            for i in range(3)
        ]
    base.update(extra)
    return base


def profile(
    username: str,
    followers: int,
    business: bool = True,
    private: bool = False,
    bio: str = "",
    url: str | None = None,
    related=(),
    posts=None,
    category: str | None = "Coffee shop",
    **extra,
):
    return {
        "inputUrl": f"https://www.instagram.com/{username}",
        "id": str(zlib.crc32(username.encode())),
        "username": username,
        "url": f"https://www.instagram.com/{username}",
        "fullName": username.replace("_", " ").title(),
        "biography": bio,
        "externalUrl": url,
        "externalUrls": [{"url": url, "title": "Website"}] if url else [],
        "followersCount": followers,
        "followsCount": 310,
        "postsCount": 240,
        "isBusinessAccount": business,
        "businessCategoryName": category if business else None,
        "private": private,
        "verified": False,
        "profilePicUrl": f"https://cdn.example.invalid/{username}/pic.jpg",
        "relatedProfiles": [
            {"id": str(i), "username": r, "is_verified": False} for i, r in enumerate(related)
        ],
        "latestPosts": posts
        if posts is not None
        else [post(username, i, days=2 + i) for i in range(9)],
        **extra,
    }


related = [
    "roast_lab_dxb",
    "beanhouse.ae",
    "private_brew",
    "jane_personal",
    "old_cafe_dxb",
    "tiny_cafe",
    "mega_coffee_chain",
    "cafe_madrid",
]
profiles = [
    profile(
        "seed_cafe",
        18000,
        bio="Specialty coffee in Dubai ☕ Order: hello@seedcafe.example",
        related=related,
        url="https://seedcafe.example",
    ),
    profile(
        "roast_lab_dxb",
        12000,
        bio="Roastery & café · Dubai Marina · +971 4 555 0101",
        related=["cafe_two_dxb"],
    ),
    profile(
        "beanhouse.ae",
        8400,
        bio="Your daily cup in Abu Dhabi. Bookings: book@beanhouse.example",
        url="https://beanhouse.ae",
    ),
    profile("private_brew", 5000, private=True),
    profile("jane_personal", 900, business=False, bio="coffee lover"),
    profile(
        "old_cafe_dxb",
        7000,
        bio="Dubai café",
        posts=[post("old_cafe_dxb", i, days=200 + i) for i in range(9)],
    ),
    profile("tiny_cafe", 150, bio="Dubai, small batch"),
    profile("mega_coffee_chain", 2_500_000, bio="Coffee for everyone, Dubai and worldwide"),
    profile(
        "cafe_madrid",
        9000,
        bio="Café de especialidad en el centro de Madrid. Ven con tus amigos y disfruta",
        url="https://cafemadrid.es",
        posts=[
            post(
                "cafe_madrid",
                i,
                caption="El mejor café de la ciudad con los amigos y la familia",
                days=3,
            )
            for i in range(9)
        ],
    ),
    profile("cafe_two_dxb", 6100, bio="Neighbourhood café in JLT, Dubai"),
    profile("hashtag_owner_dxb", 4300, bio="Pour-over bar, Dubai Design District"),
]
search = [
    dict(
        profile("search_hit_cafe", 3300, bio="Third-wave coffee · Jumeirah Dubai"),
        searchTerm="specialty coffee dubai",
        searchSource="user",
    ),
]
seed_posts = (
    [post("seed_cafe", i, "Image", days=1 + i * 3, likes=200 + i * 10) for i in range(4)]
    + [post("seed_cafe", 10 + i, "Sidecar", days=2 + i * 3) for i in range(3)]
    + [post("seed_cafe", 20 + i, "Video", days=4 + i * 3, plays=None) for i in range(3)]
    + [post("seed_cafe", 30, "Image", days=5, likes=-1, caption="Likes hidden on this one")]
)
reels = [post("seed_cafe", 20 + i, "Video", days=4 + i * 3, plays=9000 + i) for i in range(3)]
hashtag = [
    dict(post("hashtag_owner_dxb", 1), queryTag="dubaicoffee"),
    dict(post("roast_lab_dxb", 99), queryTag="dubaicoffee"),
]

for name, data in {
    "instagram-profile-scraper": profiles,
    "instagram-post-scraper": seed_posts,
    "instagram-reel-scraper": reels,
    "instagram-search-scraper": search,
    "instagram-hashtag-scraper": hashtag,
}.items():
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
print("fixtures written")
