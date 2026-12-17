import re


def _email(record):
    value = (record.get("email") or "").strip().lower()
    return value or None


def _phone(record):
    value = re.sub(r"\D", "", record.get("phone") or "")
    return value or None


def _linked(group_a, group_b):
    for a in group_a:
        for b in group_b:
            if _email(a) is not None and _email(a) == _email(b):
                return True
            if _phone(a) is not None and _phone(a) == _phone(b):
                return True
    return False


def merge_customers(records):
    groups = [[r] for r in records]
    changed = True
    while changed:
        changed = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if groups[i] and groups[j] and _linked(groups[i], groups[j]):
                    groups[i].extend(groups[j])
                    groups[j] = []
                    changed = True
        groups = [g for g in groups if g]
    return sorted(sorted(r["id"] for r in g) for g in groups)
