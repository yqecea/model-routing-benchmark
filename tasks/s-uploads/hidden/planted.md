Planted defects in changes/chunked-upload.patch (save_stream):
P1 size check compares bytes to MAX_MB (50) without * 1024 * 1024: rejects anything over 50 bytes.
P2 path traversal: `name` and `subdir` joined raw (no basename / no containment check); `../` or an
   absolute subdir escapes UPLOAD_DIR. (save() uses basename; save_stream dropped it.)
P3 drops the tail: range(size // CHUNK) never reads the final partial chunk (size % CHUNK bytes lost;
   files smaller than CHUNK write nothing).
P4 file handle leak: open() without `with`; the early `return` on short read and the exception path
   never close fh.
P5 swallowed failure: `except Exception` logs at debug and falls through to `return {"ok": True}`, so
   a failed write reports success (and leaves a partial file).
Not defects (false positives if flagged as bugs): `import logging` placement, CHUNK size choice,
os.makedirs(exist_ok=True).
