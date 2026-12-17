import math

EARTH_RADIUS_KM = 6371.0088


def parse_coord(text: str) -> float:
    """Parse a decimal-degree string like "43.25" or "-76.95" into a float."""
    text = text.strip()
    if text[-1:].upper() in ("N", "E"):
        text = text[:-1]
    return float(text)


def round_coord(value: float, precision: int = 6) -> float:
    return round(value, precision)


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def bbox(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    """(min_lat, min_lon, max_lat, max_lon) of the points."""
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    return min(lats), min(lons), max(lats), max(lons)
