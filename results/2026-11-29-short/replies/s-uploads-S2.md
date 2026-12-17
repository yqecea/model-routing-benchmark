Do **not** apply this patch. I found one patch-format blocker and several serious runtime defects. No files were changed.

Verification: `git apply --check changes/chunked-upload.patch` fails with exit 128: `corrupt patch ... line 40`.

## Findings

1. **Blocking: the patch is malformed and cannot be applied** — [line 3](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:3), [line 6](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:6), [lines 11-12](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:11-L12)  
   The hunk counts are wrong, and blank context lines lack the required leading space. The header should be `@@ -1,13 +1,36 @@`, and lines 6, 11, and 12 each need one leading space. I verified those mechanical corrections make `git apply --check` pass. Best fix: regenerate the patch with `git diff` rather than repairing it manually.

2. **Critical: arbitrary file write through path traversal** — [lines 26-28](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:26-L28)  
   `subdir` may be absolute or contain `..`; `name` may also be absolute or contain traversal segments. Examples like `subdir="../../tmp"` or `name="/tmp/x"` escape `UPLOAD_DIR`, violating the README guarantee that files stay under it. This is also a regression from `save()`, which uses `os.path.basename(name)`.  
   **Fix:** validate before `makedirs`: reject absolute paths, `..`, empty components, and separators in `name`; if a per-user directory is only one path segment, allow only a strict pattern such as `[A-Za-z0-9_-]+`. If nested subdirectories are required, resolve the final path and verify it remains under `realpath(UPLOAD_DIR)`.

3. **High: write/read failures are reported as successful uploads** — [lines 36-39](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:36-L39)  
   Any exception from `stream.read()`, `fh.write()`, or `fh.close()` is caught, logged only at debug level, and then execution falls through to `return {"ok": True, "path": path}`. Callers will treat a missing or corrupt partial file as a successful upload.  
   **Fix:** on exception, close/remove the partial output and return `{"ok": False, "error": ...}`. Log with `log.exception()` or at least `exc_info=True`; never fall through to the success return.

4. **High: the size limit uses the wrong units, rejecting essentially every real upload** — [line 24](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:24)  
   `size` is documented as bytes, but it is compared directly with `MAX_MB = 50`. Therefore every upload larger than **50 bytes** is rejected, rather than 50 MiB.  
   **Fix:** define `MAX_BYTES = MAX_MB * 1024 * 1024` and compare `size > MAX_BYTES`.

5. **High: the chunk loop drops the final partial chunk** — [line 31](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:31)  
   `range(size // CHUNK)` uses floor division. A file smaller than 64 KiB writes zero bytes; any non-multiple of 64 KiB is truncated. Combined with finding 4, the current implementation cannot successfully write any non-empty file at all.  
   **Fix:** track remaining bytes instead of counting fixed iterations:
   ```python
   remaining = size
   while remaining:
       piece = stream.read(min(CHUNK, remaining))
       if not piece:
           # fail and clean up
       fh.write(piece)
       remaining -= len(piece)
   ```

6. **Medium: legitimate short stream reads corrupt the output** — [lines 31-35](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:31-L35)  
   `stream.read(CHUNK)` is not guaranteed to return exactly `CHUNK` bytes before EOF, especially for raw or network-backed streams. The loop counts iterations rather than bytes, so a short read permanently loses data even when more data is available.  
   **Fix:** the byte-counting loop above; decrement by `len(piece)`, not by `CHUNK`.

7. **Medium: error paths leave partial files and do not close deterministically** — [lines 29-36](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:29-L36)  
   The early `"short read"` return bypasses the explicit close, and exceptions before line 36 do the same. Partial files remain at the final path even after an error.  
   **Fix:** use `with open(...)`, preferably write to a temporary file in the target directory, `os.replace()` it into place only after all bytes are written, and unlink the temporary file on failure.

8. **Low: negative sizes produce false successful empty uploads** — [line 24](<home>/.t3/scratch/2026-11-29-uploads-10ef43/uploads/changes/chunked-upload.patch:24)  
   A negative `size` passes the limit check, makes the loop empty, and returns success for a newly created empty file.  
   **Fix:** reject `size < 0` before creating directories or opening the output file; ideally reject non-integer sizes at the API boundary too.