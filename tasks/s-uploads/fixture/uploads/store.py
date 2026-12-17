import os

UPLOAD_DIR = "/srv/uploads"
MAX_MB = 50


def save(name: str, data: bytes) -> dict:
    if len(data) > MAX_MB * 1024 * 1024:
        return {"ok": False, "error": "too large"}
    path = os.path.join(UPLOAD_DIR, os.path.basename(name))
    with open(path, "wb") as fh:
        fh.write(data)
    return {"ok": True, "path": path}
