**Do not apply [`changes/chunked-upload.patch`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/changes/chunked-upload.patch) as-is.** Below are the problems found in the patch, ordered from most serious to least serious, with exact line numbers and concrete fixes. No files were modified.

---

### 1. Arbitrary file write and directory creation outside `UPLOAD_DIR` (Path Traversal)
- **Lines:** [`changes/chunked-upload.patch:26-28`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/changes/chunked-upload.patch#L26-L28)
- **Problem:** Neither `subdir` nor `name` is sanitized or boundary-checked (violating [`README.md:4`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/README.md#L4): *"Files go under `UPLOAD_DIR` only."*):
  - An absolute `subdir` (e.g., `"/etc"`) or `name` (e.g., `"/etc/cron.d/pwn"`) makes `os.path.join` discard `UPLOAD_DIR` / `target_dir` entirely.
  - `..` segments in `subdir` or `name` traverse above `UPLOAD_DIR`, and `os.makedirs(target_dir, exist_ok=True)` on line 27 creates arbitrary directories outside `UPLOAD_DIR` before any file check happens.
  - Unlike `save()` on line 16 (which calls `os.path.basename(name)`), `save_stream()` accepts directory separators in `name`, and an empty/`.`/`..` `name` resolves to a directory path.
  - Existing symlinks inside `UPLOAD_DIR` or `subdir` can also point outside `UPLOAD_DIR`.
- **Concrete fix:** Canonicalize `UPLOAD_DIR` and both resolved paths with `os.path.realpath`, validate `name` is a plain filename (not empty, `.`, or `..`), and verify containment with `os.path.commonpath` **before** calling `os.makedirs` or `open`:
  ```python
  base_dir = os.path.realpath(UPLOAD_DIR)
  filename = os.path.basename(name)
  if not filename or filename in {".", ".."} or filename != name:
      return {"ok": False, "error": "invalid name"}
  if os.path.isabs(subdir):
      return {"ok": False, "error": "invalid subdir"}
  target_dir = os.path.realpath(os.path.join(base_dir, subdir))
  if os.path.commonpath([base_dir, target_dir]) != base_dir:
      return {"ok": False, "error": "invalid subdir"}
  os.makedirs(target_dir, exist_ok=True)
  path = os.path.realpath(os.path.join(target_dir, filename))
  if os.path.commonpath([target_dir, path]) != target_dir:
      return {"ok": False, "error": "invalid path"}
  ```

---

### 2. Swallowed exceptions silently return `{"ok": True, "path": path}`
- **Lines:** [`changes/chunked-upload.patch:37-39`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/changes/chunked-upload.patch#L37-L39)
- **Problem:** Any `Exception` raised while reading from `stream`, writing to `fh`, or closing `fh` (e.g., `OSError`, disk full, permission denied, stream error) is caught, logged only at `DEBUG` without a traceback, and execution falls through to line 39 returning `{"ok": True, "path": path}`. Callers are told the upload succeeded when the file is missing or corrupted.
- **Concrete fix:** Log with `log.exception(...)`, clean up any partial file, and return an error result instead of falling through:
  ```python
  except Exception as exc:
      log.exception("upload failed for %s", name)
      return {"ok": False, "error": str(exc)}
  return {"ok": True, "path": path}
  ```

---

### 3. Size check compares bytes to `MAX_MB` (`50` bytes instead of `50` MB) and permits negative `size`
- **Lines:** [`changes/chunked-upload.patch:24-25`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/changes/chunked-upload.patch#L24-L25)
- **Problem:**
  - `MAX_MB` is `50` (line 8), not bytes (`MAX_MB * 1024 * 1024` as in `save()` on line 14). Every upload larger than **50 bytes** is rejected with `"too large"`.
  - Negative `size` values pass `if size > ...`, skip the loop (`range(size // CHUNK)` is empty), create/truncate a 0-byte file, and return `ok: True`.
- **Concrete fix:** Define `MAX_BYTES = MAX_MB * 1024 * 1024` at module level (use it in both `save` and `save_stream`) and reject invalid/negative sizes:
  ```python
  if isinstance(size, bool) or not isinstance(size, int) or size < 0:
      return {"ok": False, "error": "invalid size"}
  if size > MAX_BYTES:
      return {"ok": False, "error": "too large"}
  ```

---

### 4. Data truncation / 0-byte files from `size // CHUNK` and unhandled partial reads
- **Lines:** [`changes/chunked-upload.patch:31-35`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/changes/chunked-upload.patch#L31-L35)
- **Problem:**
  - `range(size // CHUNK)` truncates the trailing `size % CHUNK` bytes of every upload whose size is not an exact multiple of 64 KiB—and writes **0 bytes** for any upload smaller than `CHUNK` (65,536 bytes), while still returning `{"ok": True, "path": path}`.
  - If `stream.read(CHUNK)` returns a partial chunk (`0 < len(piece) < CHUNK`), the fixed `range(size // CHUNK)` loop still finishes early and silently writes fewer than `size` bytes without returning `"short read"`.
- **Concrete fix:** Loop on `remaining = size` and read up to `min(CHUNK, remaining)` per iteration, subtracting `len(piece)`:
  ```python
  remaining = size
  while remaining > 0:
      piece = stream.read(min(CHUNK, remaining))
      if not piece:
          return {"ok": False, "error": "short read"}
      fh.write(piece)
      remaining -= len(piece)
  ```

---

### 5. File descriptor leak and partial/corrupt file left on disk on short read or exception
- **Lines:** [`changes/chunked-upload.patch:29-36`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/changes/chunked-upload.patch#L29-L36)
- **Problem:**
  - `fh = open(path, "wb")` is not wrapped in a `with` statement or `finally` block. Returning on line 34 (`"short read"`) or raising before line 36 leaks the open file handle.
  - Writing directly to `path` also overwrites any existing file immediately and leaves truncated data at `path` if the upload fails mid-stream.
- **Concrete fix:** Write to a temporary file in `target_dir` using a `with` context manager, unlink it on failure/`"short read"`, and atomically move it into place on success with `os.replace`:
  ```python
  import tempfile

  fd, tmp_path = tempfile.mkstemp(dir=target_dir, prefix=".tmp_")
  try:
      with os.fdopen(fd, "wb") as fh:
          remaining = size
          while remaining > 0:
              piece = stream.read(min(CHUNK, remaining))
              if not piece:
                  raise EOFError("short read")
              fh.write(piece)
              remaining -= len(piece)
      os.replace(tmp_path, path)
  except EOFError:
      if os.path.exists(tmp_path):
          os.unlink(tmp_path)
      return {"ok": False, "error": "short read"}
  except Exception as exc:
      if os.path.exists(tmp_path):
          os.unlink(tmp_path)
      log.exception("upload failed for %s", name)
      return {"ok": False, "error": str(exc)}
  ```

---

### 6. Invalid unified-diff hunk line counts in patch header
- **Line:** [`changes/chunked-upload.patch:3`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/changes/chunked-upload.patch#L3)
- **Problem:** The hunk header declares `@@ -1,14 +1,37 @@`, but [`uploads/store.py`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/uploads/store.py) has 13 lines and the hunk actually contains 13 old lines and 36 new lines. Strict patch appliers (such as `git apply`) can reject this as a corrupt patch.
- **Concrete fix:** Update line 3 to `@@ -1,13 +1,36 @@` (or regenerate the diff cleanly with `diff -u` / `git diff`).

---

**Pre-existing issue in base [`uploads/store.py:7-13`](<home>/.t3/scratch/2026-11-29-uploads-b77403/uploads/uploads/store.py#L7-L13):** `save()` does not call `os.makedirs(UPLOAD_DIR, exist_ok=True)` and does not guard against `os.path.basename(name)` evaluating to `""`, `"."`, or `".."`.