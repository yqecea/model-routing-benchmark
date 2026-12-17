from collections import Counter

from .parse import LEVELS, parse_line


def summarize(lines, since=None):
    """Count records per level. Blank lines are skipped; lines that are not records count as malformed."""
    counts = {level: 0 for level in LEVELS}
    counts["malformed"] = 0
    entries = []
    for line in lines:
        if not line.strip():
            continue
        entry = parse_line(line)
        if entry is None:
            counts["malformed"] += 1
            continue
        if since is not None and entry.ts < since:
            continue
        counts[entry.level] += 1
        entries.append(entry)
    return counts, entries


def top_messages(entries, n=5, level="ERROR"):
    """The n most frequent messages at `level`, as (message, count), most frequent first."""
    c = Counter(e.message for e in entries if e.level == level)
    return c.most_common(n)
