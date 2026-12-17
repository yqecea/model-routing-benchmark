"""Aggregates -> the plain-text digest. Downstream tooling diffs these reports day to day, so the layout is fixed."""
import copy
import math


def p95(values: list[float]) -> float:
    s = sorted(values)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def _pct(part: int, whole: int) -> str:
    return f"{100.0 * part / whole:5.1f}%" if whole else "  0.0%"


def render(agg, sessions, counts, cfg) -> str:
    routes = copy.deepcopy(agg.route_ms)  # rendering must never mutate the aggregator
    total = counts["events"]
    out = ""
    out += "Traffic digest\n"
    out += "==============\n"
    if agg.first_ts is not None:
        out += f"window      {agg.first_ts:%Y-%m-%d %H:%M:%S} .. {agg.last_ts:%Y-%m-%d %H:%M:%S} UTC\n"
    out += f"events      {total}\n"
    out += f"duplicates  {counts['duplicates']}\n"
    out += f"malformed   {counts['malformed']}\n"
    out += f"slow        {agg.slow} (>= {cfg.slow_ms:g} ms)\n"
    out += "\n"

    out += f"Top routes\n{'route':<26} {'hits':>8} {'mean ms':>9} {'p95 ms':>9} {'5xx':>6}\n"
    ranked = sorted(routes.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for route, ms in ranked[: cfg.top_routes]:
        out += f"{route:<26} {len(ms):>8} {sum(ms) / len(ms):>9.1f} {p95(ms):>9.1f} {agg.route_errors[route]:>6}\n"
    rest = ranked[cfg.top_routes:]
    if rest:
        out += f"{'(' + str(len(rest)) + ' more routes)':<26} {sum(len(ms) for _, ms in rest):>8}\n"
    out += "\n"

    out += "Status\n"
    for cls in sorted(agg.statuses):
        out += f"  {cls:<6} {agg.statuses[cls]:>8} {_pct(agg.statuses[cls], total)}\n"
    out += "Methods\n"
    for m in sorted(agg.methods):
        out += f"  {m:<7} {agg.methods[m]:>8}\n"
    out += "\n"

    out += "Regions\n"
    regions = sorted(agg.regions.items(), key=lambda kv: (-kv[1], kv[0]))
    for name, n in regions[: cfg.top_regions]:
        out += f"  {name:<18} {n:>8} {_pct(n, total)}\n"
    others = sum(n for _, n in regions[cfg.top_regions:])
    if others:
        out += f"  {'(other regions)':<18} {others:>8} {_pct(others, total)}\n"
    out += "\n"

    out += "Devices\n"
    for name in sorted(agg.devices):
        out += f"  {name:<8} {agg.devices[name]:>8} {_pct(agg.devices[name], total)}\n"
    out += "\n"

    out += "Hourly\n"
    peak = max(agg.hours.values(), default=0)
    for h in range(24):
        n = agg.hours.get(h, 0)
        bar = "#" * (round(40 * n / peak) if peak else 0)
        out += f"  {h:02d}  {n:>7}  {bar}\n"
    out += "\n"

    out += "Sessions\n"
    out += f"  users              {sessions.users}\n"
    out += f"  sessions           {sessions.sessions}\n"
    out += f"  events/session     {sessions.mean_events:.2f}\n"
    out += f"  median length      {sessions.median_duration_s:.1f} s\n"
    out += f"  longest            {sessions.longest_s:.1f} s\n"
    out += f"  bounce rate        {100.0 * sessions.bounce_rate:.1f}%\n"
    return out
