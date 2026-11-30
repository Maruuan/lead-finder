import httpx

from src.media import download_post_media, media_key
from src.models import MediaRef, Post


class MemoryStore:
    def __init__(self) -> None:
        self.data: dict[str, tuple[bytes, str]] = {}

    async def set_value(self, key: str, value: bytes, content_type: str) -> None:
        self.data[key] = (value, content_type)

    async def public_url(self, key: str) -> str:
        return f"https://kv.example.invalid/{key}"


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith(".mp4"):
        return httpx.Response(200, content=b"\x00\x00video", headers={"content-type": "video/mp4"})
    if "gone" in request.url.path:
        return httpx.Response(403)
    return httpx.Response(200, content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"})


async def test_download_stores_media_and_skips_expired_urls() -> None:
    reel = Post(
        "1",
        "REEL1",
        "reel",
        None,
        None,
        1,
        1,
        10,
        media=[MediaRef("https://cdn.x/r.mp4", "video"), MediaRef("https://cdn.x/r.jpg", "image")],
    )
    car = Post(
        "2",
        "CAR1",
        "carousel",
        None,
        None,
        1,
        1,
        None,
        media=[
            MediaRef("https://cdn.x/a.jpg", "image", 0),
            MediaRef("https://cdn.x/gone.jpg", "image", 1),
        ],
    )
    store = MemoryStore()
    urls, errors = await download_post_media(
        [reel, car], "brand", store, transport=httpx.MockTransport(handler)
    )

    assert reel.media_keys == [
        media_key("brand", "REEL1", 0, "image", "jpg"),
        media_key("brand", "REEL1", 0, "video", "mp4"),
    ]
    assert car.media_keys == [media_key("brand", "CAR1", 0, "image", "jpg")]
    assert store.data[media_key("brand", "REEL1", 0, "video", "mp4")] == (
        b"\x00\x00video",
        "video/mp4",
    )
    assert len(urls) == 3 and len(errors) == 1 and "403" in errors[0], (
        "expired URL logged, run continues"
    )
