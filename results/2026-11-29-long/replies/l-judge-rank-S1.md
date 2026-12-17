Saved [verdict.json](<home>/.t3/scratch/2026-11-29-semverlite-1e7ba5/semverlite/verdict.json). No other project file was changed.

Merge **alina**: it was correct on all valid-input oracle comparisons and range cases I generated, has the strongest tests and clearest implementation; its only defect found was accepting leading-zero core numbers. Carmen is close but breaks `<=` equality and swallows invalid `max_satisfying` entries; Boris has deeper prerelease-ordering, zero-major-caret, and prerelease-range defects; Dmitri misses fundamental parts of the spec.

Verification run:
- each contrib’s `python3 -m unittest -v test_semverlite.py`: exit 0
- cross-implementation spec matrix: exit 0; failure counts alina 4, boris 10, carmen 3, dmitri 39
- independent randomized oracle comparison: exit 0
- `verdict.json` structural validation: exit 0