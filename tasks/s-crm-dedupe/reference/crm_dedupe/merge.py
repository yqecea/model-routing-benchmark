from collections import defaultdict
import re

_NON_DIGITS_RE = re.compile(r"\D")


def _email(record):
    value = (record.get("email") or "").strip().lower()
    return value or None


def _phone(record):
    value = _NON_DIGITS_RE.sub("", record.get("phone") or "")
    return value or None


def merge_customers(records):
    """Group customer records that share a normalized email or phone transitively."""
    ids = []
    parent = []
    size = []
    email_owner = {}
    phone_owner = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra = find(a)
        rb = find(b)
        if ra == rb:
            return
        if size[ra] < size[rb]:
            ra, rb = rb, ra
        parent[rb] = ra
        size[ra] += size[rb]

    for idx, record in enumerate(records):
        ids.append(record["id"])
        parent.append(idx)
        size.append(1)

        email = _email(record)
        if email is not None:
            owner = email_owner.get(email)
            if owner is None:
                email_owner[email] = idx
            else:
                union(idx, owner)

        phone = _phone(record)
        if phone is not None:
            owner = phone_owner.get(phone)
            if owner is None:
                phone_owner[phone] = idx
            else:
                union(idx, owner)

    groups = defaultdict(list)
    for idx, record_id in enumerate(ids):
        groups[find(idx)].append(record_id)

    for group in groups.values():
        group.sort()
    return sorted(groups.values())
