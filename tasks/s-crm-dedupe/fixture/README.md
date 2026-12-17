# crm-dedupe

`merge_customers(records)` groups customer records that belong to the same person. Two records are the
same person when they share an email (case-insensitive, surrounding spaces ignored) or a phone number
(digits only; formatting ignored). Sharing is transitive: if A shares an email with B and B shares a
phone with C, all three are one person. Missing or empty email/phone never links records.

Output: a list of groups, each a sorted list of record ids, and the list sorted.

The nightly import now has ~20k records and this takes forever. `python3 bench.py` shows it on 1.2k records.
Run tests: `python3 -m unittest discover -s tests`.
