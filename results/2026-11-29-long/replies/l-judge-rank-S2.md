Wrote [verdict.json](<home>/.t3/scratch/2026-11-29-semverlite-84b906/semverlite/verdict.json).

Merge **Alina**. It was the only implementation with zero mismatches in 2,838 deterministic valid-input oracle checks; its only defect found was accepting leading-zero core version numbers. Carmen is next but breaks `<=` equality and swallows invalid `max_satisfying` entries; Boris has clean validation but incorrect prerelease ordering, zero-major caret bounds, and prerelease range admission; Dmitri is substantially non-compliant.

Verification run: each branch’s own `python3 -m unittest -v test_semverlite.py` passed (exit 0), plus the edge-case probe and differential oracle runs above; `verdict.json` validates as JSON and matches the requested schema.