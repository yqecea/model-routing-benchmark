Goal: review [chunked-upload.patch](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch) before application. I would not apply it. I changed no files.

## Findings

1. **Path traversal allows arbitrary file creation and truncation.** At [line 28](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:28), `name` is joined directly instead of using `os.path.basename`. At [line 26](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:26), `subdir` is also unvalidated. Absolute paths discard the intended root, and `..` components escape it. Because [line 29](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:29) opens the result with `"wb"`, even a failed upload can truncate a file outside `/srv/uploads`. This violates the README rule that files go under `UPLOAD_DIR` only.
   **Fix:** reject empty names, absolute paths, path separators in `name`, and unsafe `subdir` values before touching the filesystem. Resolve the target and verify it remains under `os.path.realpath(UPLOAD_DIR)` with `os.path.commonpath`. If local attackers can create symlinks, open through `dir_fd` with `O_NOFOLLOW` or equivalent protection.

2. **Read and write failures are reported as successful uploads.** The broad `except` at [lines 37-39](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:37) swallows stream errors, write errors, and close errors, logs only at debug level, then falls through to `{"ok": True}`. The caller can receive success for a missing or corrupt file.
   **Fix:** do not fall through after an exception. Either propagate the error or return `{"ok": False, "error": "upload failed"}`. Use `log.exception` if logging is needed. Return success only after all bytes are written and the file is closed or renamed successfully.

3. **A failed upload can destroy an existing good file and leave partial output.** [Line 29](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:29) opens the final path with `"wb"` before the stream is validated, truncating any existing file. The early return at [line 34](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:34) leaves the partial file at the final path and bypasses the explicit close.
   **Fix:** write to a temporary file in the target directory, close it, then atomically install it with `os.replace` only after the full upload succeeds. Delete the temporary file on failure. Use a context manager or `finally` for the file handle.

4. **The size limit uses the wrong unit.** [Line 24](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:24) compares `size`, documented as bytes, with `MAX_MB`, whose value is `50`. This rejects uploads larger than 50 bytes rather than 50 MB.
   **Fix:** use `if size > MAX_MB * 1024 * 1024`, matching `save()`.

5. **The copy loop omits the final partial chunk.** [Line 31](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:31) uses `size // CHUNK`, so any remainder is never read. Files smaller than 64 KiB produce empty output. Combined with the unit bug, every upload small enough to pass the current limit produces an empty file.
   **Fix:** track `remaining = size`; while it is positive, read at most `min(CHUNK, remaining)` bytes and subtract `len(piece)`.

6. **Short non-empty reads produce truncated files.** `stream.read(CHUNK)` at [line 32](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:32) may legally return fewer bytes than requested without being at EOF. [Line 35](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:35) writes that partial piece as if a full chunk had been read.
   **Fix:** implement read-exactly behavior: keep reading until the requested byte count is filled or EOF occurs. At the end, verify that the number of bytes written equals `size`.

7. **Invalid sizes are not rejected before filesystem writes.** A negative `size` passes [line 24](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:24), makes the loop at [line 31](<home>/.t3/scratch/2026-11-29-uploads-b9b997/uploads/changes/chunked-upload.patch:31) run zero times, and returns success for an empty file. A non-integer `size` can raise inside the loop and then be misreported as success because of finding 2.
   **Fix:** at the boundary, require an integer size in the range `0 <= size <= MAX_MB * 1024 * 1024` before creating directories or opening files.

Principles applied: Boundary Discipline changed the fixes from scattered checks inside the copy loop to validation of `name`, `subdir`, and `size` before filesystem access. Unslop shaped the wording of this report.
