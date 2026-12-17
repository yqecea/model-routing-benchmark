"""User-agent string -> the device class shown in the report."""
from functools import lru_cache

BOT_MARKERS = ("bot", "crawler", "spider", "slurp", "curl/", "python-requests", "headless")
TABLET_MARKERS = ("ipad", "tablet", "kindle", "silk/")
MOBILE_MARKERS = ("mobile", "iphone", "android", "opera mini")


@lru_cache(maxsize=256)
def device_class(ua: str) -> str:
    s = ua.lower()
    if not s:
        return "unknown"
    if any(m in s for m in BOT_MARKERS):
        return "bot"
    if any(m in s for m in TABLET_MARKERS):
        return "tablet"
    if any(m in s for m in MOBILE_MARKERS):
        return "mobile"
    if "mozilla/" in s or "opera/" in s:
        return "desktop"
    return "other"
