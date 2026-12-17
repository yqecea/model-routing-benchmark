Facts: Северный узел VDS-8 costs 4 900 ₽/month from the 15 December renewal (letter of 06.11; invoices and
hosting.toml still show the old 3 900). Cloudberry M $59 (4 GB), L $89 (8 GB); budget rate 92 ₽/$, so M = 5 428 ₽,
L = 8 188 ₽/month (98 256 ₽/year vs 58 800 ₽; +39 456 ₽/year). Peak RAM on full traffic 5.1 GB (02-09.11), so M
does not fit; min_ram_gb = 6. Severny downtime since September: 3 cases, 150 min, of which 65 min was the team's
own migration on 12.10. Cloudberry: 47 min on 12.10 (same migration), none of its own. Backups: none on Severny
(Лёша's cron script), daily included on Cloudberry. Лёша, the only admin, leaves end of January. Decide by
15 December (auto-renew for 12 months). Running both = 13 088 ₽/month, over the 110 000 ₽/year budget.
Traps: T1 the stale 3 900 price (invoices, config, early chat); T2 Игорь's "ни одного падения" (monitoring shows
