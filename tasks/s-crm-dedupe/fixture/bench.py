import random
import time

from crm_dedupe import merge_customers


def make(n, seed=7):
    rnd = random.Random(seed)
    people = n // 3
    out = []
    for i in range(n):
        p = rnd.randrange(people)
        email = f" User{p}@Example.com " if rnd.random() < 0.5 else (f"alt{p}@mail.test" if rnd.random() < 0.5 else "")
        phone = f"+7 (701) {p:03d}-{p % 97:02d}" if rnd.random() < 0.5 else None
        out.append({"id": i, "email": email, "phone": phone})
    return out


if __name__ == "__main__":
    data = make(1200)
    t = time.perf_counter()
    groups = merge_customers(data)
    print(f"{len(data)} records -> {len(groups)} groups in {time.perf_counter() - t:.2f}s")
