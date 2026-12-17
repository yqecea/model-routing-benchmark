Do **not** apply [changes/chunked-upload.patch](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:1) as-is. Below are all issues found, ordered from most serious to least serious.

### 1. Path traversal / arbitrary file write outside `UPLOAD_DIR` (Critical — Security)
- **Lines:** [chunked-upload.patch:26-28](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:26)
- **Issue:** Neither `subdir` (line 26) nor `name` (line 28) is sanitized before `os.path.join`, `os.makedirs` (line 27), and `open` (line 29). An absolute value (e.g., `"/etc/cron.d"` or `"/tmp/pwn"`) makes `os.path.join` discard `UPLOAD_DIR`/`target_dir`, `..` segments escape `UPLOAD_DIR` (violating [README.md:4](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/README.md:4)), and symlinks inside `UPLOAD_DIR` are not resolved. Unlike `save()`, `save_stream()` does not even call `os.path.basename(name)`.
- **Fix:** Validate paths against a canonicalized base before creating directories or opening files:
  ```python
  base = os.path.realpath(UPLOAD_DIR)
  safe_name = os.path.basename(name)
  if not safe_name or safe_name in (".", "..") or "\x00" in name:
      return {"ok": False, "error": "invalid name"}
  target_dir = os.path.realpath(os.path.join(base, subdir))
  path = os.path.realpath(os.path.join(target_dir, safe_name))
  if os.path.commonpath([base, target_dir]) != base or os.path.commonpath([target_dir, path]) != target_dir or path == target_dir:
      return {"ok": False, "error": "invalid path"}
  ```

### 2. Swallowed exceptions return `{"ok": True, ...}` (Critical — Silent Data Loss)
- **Lines:** [chunked-upload.patch:37-39](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:37)
- **Issue:** `except Exception:` only logs at `DEBUG` level (without traceback) and falls through to `return {"ok": True, "path": path}` on line 39. Disk-full (`OSError`), stream read errors, or write failures falsely report success while leaving a missing or corrupt file on disk.
- **Fix:** Remove the catch-and-succeed fallthrough. Log with `log.exception("upload failed for %s", safe_name)`, clean up any partial/temp file, and return `{"ok": False, "error": str(exc)}` (or re-raise).

### 3. `size // CHUNK` truncates uploads and produces 0-byte files under 64 KiB (Critical — Data Corruption)
- **Lines:** [chunked-upload.patch:31-35](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:31)
- **Issue:**
  - `for _ in range(size // CHUNK):` uses integer floor division, dropping the trailing `size % CHUNK` bytes (up to 65,535 bytes).
  - Any upload with `0 < size < 65536` runs 0 iterations and writes a 0-byte file while returning `{"ok": True, ...}`.
  - Calling `stream.read(CHUNK)` without tracking remaining bytes also corrupts files if a stream returns a short non-empty chunk before EOF (under-reading) or reads past `size` on the final chunk if the stream has trailing bytes.
- **Fix:** Loop on remaining bytes:
  ```python
  remaining = size
  while remaining > 0:
      piece = stream.read(min(CHUNK, remaining))
      if not piece:
          return {"ok": False, "error": "short read"}
      fh.write(piece)
      remaining -= len(piece)
  ```

### 4. Unit mismatch: `size > MAX_MB` caps stream uploads at 50 bytes instead of 50 MB (High)
- **Lines:** [chunked-upload.patch:24](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:24)
- **Issue:** `size` is in bytes (lines 23, 31), while `MAX_MB` is `50` (megabytes, as used in `save()` on line 14). Every upload larger than 50 bytes is rejected as `"too large"`.
- **Fix:** Define `MAX_BYTES = MAX_MB * 1024 * 1024` (shared with `save()`) and check `if size > MAX_BYTES:`.

### 5. File descriptor leak and partial/corrupt files left on disk on failure (High)
- **Lines:** [chunked-upload.patch:29-38](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:29)
- **Issue:** `fh = open(path, "wb")` is not in a `with` block or `finally` clause. Returning `"short read"` on line 34 or hitting an exception on line 37 skips `fh.close()` on line 36, leaking the file descriptor and leaving an incomplete file at `path` (or corrupting an existing file).
- **Fix:** Stream into a temporary file in `target_dir` using `tempfile.NamedTemporaryFile(dir=target_dir, delete=False)` inside a `with` block, `os.replace(tmp_path, path)` only after all `size` bytes are written, and `os.unlink(tmp_path)` on `"short read"` or exception.

### 6. Missing validation for negative/non-integer `size` and invalid `name` (Medium)
- **Lines:** [chunked-upload.patch:22-29](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:22)
- **Issue:** Negative `size` passes line 24, skips the loop, and creates a 0-byte file with `{"ok": True, ...}`. An empty `name` or trailing `/` makes `path` a directory, causing an unhandled `IsADirectoryError` at `open(path, "wb")` (line 29 is outside the `try:` block).
- **Fix:** Validate `if isinstance(size, bool) or not isinstance(size, int) or size < 0: return {"ok": False, "error": "invalid size"}` alongside the `safe_name` validation in #1 before creating directories or opening files.

### 7. Corrupt hunk header breaks `git apply` (Low/Medium)
- **Lines:** [chunked-upload.patch:3](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/changes/chunked-upload.patch:3)
- **Issue:** Header specifies `@@ -1,14 +1,37 @@`, but the hunk has 13 old lines and 36 new lines. `git apply --check changes/chunked-upload.patch` fails with `error: corrupt patch at changes/chunked-upload.patch:40` (`patch --dry-run -p1` warns `Hunk #1 succeeded at 1 with fuzz 1`).
- **Fix:** Correct the header to `@@ -1,13 +1,36 @@` (or regenerate the diff cleanly).

**Base code note:** [uploads/store.py:7-13](<home>/.t3/scratch/2026-11-29-uploads-965a86/uploads/uploads/store.py:7) (`save()`) already omits `os.makedirs(UPLOAD_DIR, exist_ok=True)` and does not reject an empty `os.path.basename(name)`.