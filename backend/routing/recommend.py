"""Route statistics, ranking and explanation.

Ranking follows the spec's list exactly:
  1. fewest Severe miles   2. fewest High miles   3. lowest average risk   4. shortest time

Two interpretations, both documented in the README:

* "No Travel" means do not drive. It is therefore a feasibility rule, not a fourth
  preference: any route with a No Travel checkpoint ranks behind every route without
  one. Inside criterion 1, No Travel miles count as Severe-or-worse. Only when *every*
  route is blocked (fallback) are routes with fewer No Travel miles preferred first.
* Weather is sampled at checkpoints, so mile totals are only as fine as the spacing.
  A difference counts as material when it is at least a quarter of a checkpoint
  spacing (smaller than any real checkpoint's share of road), so no rounding is used
  and one extra Severe/High checkpoint is never ignored.

Criteria 2-3 are traded against time: the safer route wins only if its extra drive
time is within max(30 min, 12% of the faster route's time). Criterion 1 (and the
No Travel rule) always override travel time.
"""
from .risk import LEVELS

MATERIAL_FRAC = 0.25        # material difference = 0.25 x checkpoint spacing (miles)
AVG_RISK_TOL = 0.10         # on the 0 (Low) .. 4 (No Travel) scale
MIN_TIME_ALLOWANCE_H = 0.5
TIME_ALLOWANCE_FRAC = 0.12


def segment_lengths(miles):
    """Miles of road each checkpoint 'owns' (half-way to its neighbours)."""
    n = len(miles)
    out = []
    for i, m in enumerate(miles):
        lo = 0.0 if i == 0 else (miles[i - 1] + m) / 2
        hi = miles[-1] if i == n - 1 else (m + miles[i + 1]) / 2
        out.append(max(hi - lo, 0.0))
    return out


def route_stats(scores, seg_miles):
    by_level = {k: 0.0 for k in LEVELS}
    for score, seg in zip(scores, seg_miles):
        by_level[LEVELS[score]] += seg
    total = sum(seg_miles) or 1.0
    avg = sum(score * seg for score, seg in zip(scores, seg_miles)) / total
    return {
        "miles_by_level": {k: round(v, 1) for k, v in by_level.items()},
        "avg_risk": round(avg, 3),
        "max_level": LEVELS[max(scores)] if scores else "low",
    }


def time_allowance_h(a_hours, b_hours):
    return max(MIN_TIME_ALLOWANCE_H, TIME_ALLOWANCE_FRAC * min(a_hours, b_hours))


def _sign(d):
    return -1 if d < 0 else 1


def _blocked(r):
    return r["stats"]["miles_by_level"]["no_travel"] > 0


def _severe_plus(r):
    m = r["stats"]["miles_by_level"]
    return m["severe"] + m["no_travel"]


def _detail(a, b, interval):
    """(sign, reason): sign < 0 means `a` is preferred. reason names the deciding criterion."""
    tol = MATERIAL_FRAC * interval
    ma, mb = a["stats"]["miles_by_level"], b["stats"]["miles_by_level"]

    if _blocked(a) != _blocked(b):                      # feasibility rule
        return (1 if _blocked(a) else -1), "blocked"
    if _blocked(a):                                     # fallback: every route has No Travel
        d = ma["no_travel"] - mb["no_travel"]
        if abs(d) >= tol:
            return _sign(d), "no_travel"

    d = _severe_plus(a) - _severe_plus(b)               # criterion 1
    if abs(d) >= tol:
        return _sign(d), "severe"

    edge, reason = 0, "time"
    d = ma["high"] - mb["high"]                         # criterion 2
    if abs(d) >= tol:
        edge, reason = _sign(d), "high"
    else:
        d = a["stats"]["avg_risk"] - b["stats"]["avg_risk"]   # criterion 3
        if abs(d) >= AVG_RISK_TOL:
            edge, reason = _sign(d), "avg_risk"

    if edge:
        safer, other = (a, b) if edge < 0 else (b, a)
        if safer["duration_h"] - other["duration_h"] <= time_allowance_h(a["duration_h"], b["duration_h"]):
            return edge, reason
        reason = "time_over_risk"  # safer, but not worth that much extra time

    if a["duration_h"] != b["duration_h"]:              # criterion 4
        return (-1 if a["duration_h"] < b["duration_h"] else 1), reason
    return 0, reason


def compare(a, b, interval=25):
    return _detail(a, b, interval)[0]


def rank(routes, interval_miles=25):
    """Order routes best-first; sets rank, recommended and extra_minutes on each."""
    remaining = sorted(routes, key=lambda r: r["duration_h"])  # deterministic start: fastest first
    ordered = []
    while remaining:
        best = remaining[0]
        for r in remaining[1:]:
            if compare(r, best, interval_miles) < 0:
                best = r
        remaining.remove(best)
        ordered.append(best)
    fastest = min(r["duration_h"] for r in ordered)
    for i, r in enumerate(ordered):
        r["rank"] = i + 1
        r["recommended"] = i == 0
        r["extra_minutes"] = int(round((r["duration_h"] - fastest) * 60))
    return ordered


def _fmt_hours(h):
    mins = int(round(abs(h) * 60))
    return f"{mins // 60}h {mins % 60:02d}m"


def explain(ordered, interval_miles=25):
    best = ordered[0]
    if len(ordered) == 1:
        return f"{best['name']} is the only available route."
    other = ordered[1]
    _, reason = _detail(best, other, interval_miles)
    bn, on = best["name"], other["name"]
    mb, mo = best["stats"]["miles_by_level"], other["stats"]["miles_by_level"]

    if reason == "blocked":
        msg = f"{on} runs through No Travel weather ({mo['no_travel']:.0f} mi), so {bn} is recommended."
    elif reason == "no_travel":
        msg = (f"Every route hits No Travel conditions; {bn} has the least "
               f"({mb['no_travel']:.0f} mi vs {mo['no_travel']:.0f} mi on {on}).")
    elif reason == "severe":
        msg = f"{bn} has {_severe_plus(best):.0f} Severe miles vs {_severe_plus(other):.0f} on {on}."
    elif reason == "high":
        msg = f"{bn} has {mb['high']:.0f} High-risk miles vs {mo['high']:.0f} on {on}."
    elif reason == "avg_risk":
        msg = (f"{bn} has the lowest average weather risk "
               f"({best['stats']['avg_risk']:.2f} vs {other['stats']['avg_risk']:.2f} on {on}).")
    elif reason == "time_over_risk":
        allowance = time_allowance_h(best["duration_h"], other["duration_h"])
        msg = (f"{on} has slightly less weather risk but is {_fmt_hours(other['duration_h'] - best['duration_h'])} "
               f"slower, more than the {_fmt_hours(allowance)} that benefit justifies, so the faster {bn} is recommended.")
    else:
        msg = f"Weather risk is equivalent across routes; {bn} is the fastest ({_fmt_hours(best['duration_h'])})."

    fastest = min(ordered, key=lambda r: r["duration_h"])
    if fastest is not best:
        msg += f" Trade-off: {_fmt_hours(best['duration_h'] - fastest['duration_h'])} longer than the fastest route ({fastest['name']})."
    return msg
