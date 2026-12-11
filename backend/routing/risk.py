"""Weather risk classification (thresholds + load rules from the spec).

Band edges are lower-bound inclusive, e.g. wind 25.0 is Moderate, 35.0 is High.
Rain and snow "No Travel" are strictly greater-than (spec: >1.00, >3.0), so
exactly 1.00 in/hr rain is Severe.
"""
from dataclasses import dataclass

LEVELS = ("low", "moderate", "high", "severe", "no_travel")
LEVEL_LABELS = {"low": "Low", "moderate": "Moderate", "high": "High", "severe": "Severe", "no_travel": "No Travel"}
LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)


def wind_level(mph):
    if mph >= 55:
        return NO_TRAVEL
    if mph >= 45:
        return SEVERE
    if mph >= 35:
        return HIGH
    if mph >= 25:
        return MODERATE
    return LOW


def rain_level(in_hr):
    if in_hr > 1.00:
        return NO_TRAVEL
    if in_hr >= 0.50:
        return SEVERE
    if in_hr >= 0.25:
        return HIGH
    if in_hr >= 0.10:
        return MODERATE
    return LOW


def snow_level(in_hr):
    if in_hr > 3.0:
        return NO_TRAVEL
    if in_hr >= 2.0:
        return SEVERE
    if in_hr >= 1.0:
        return HIGH
    if in_hr >= 0.5:
        return MODERATE
    return LOW


@dataclass(frozen=True)
class Risk:
    score: int
    drivers: tuple = ()
    load_adjusted: bool = False

    @property
    def level(self):
        return LEVELS[self.score]


def assess(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Risk at one checkpoint: worst of wind/rain/snow, then the load rules."""
    w, r, s = wind_level(wind_mph), rain_level(rain_in_hr), snow_level(snow_in_hr)
    base = max(w, r, s)
    score = base

    if wind_mph >= 55:                                  # any load
        score = NO_TRAVEL
    elif wind_mph >= 45 and load_lb > 30000:            # 45-54 mph, heavy
        score = NO_TRAVEL
    elif wind_mph >= 35 and load_lb > 40000:            # 35-44 mph, very heavy
        score = max(score, SEVERE)

    adjusted = score > base
    drivers = []
    if w:
        drivers.append(f"Wind {wind_mph:.1f} mph ({LEVEL_LABELS[LEVELS[w]]})")
    if r:
        drivers.append(f"Rain {rain_in_hr:.2f} in/hr ({LEVEL_LABELS[LEVELS[r]]})")
    if s:
        drivers.append(f"Snow {snow_in_hr:.2f} in/hr ({LEVEL_LABELS[LEVELS[s]]})")
    if adjusted:
        drivers.append(f"{load_lb:,.0f} lb load raises wind risk to {LEVEL_LABELS[LEVELS[score]]}")
    return Risk(score=score, drivers=tuple(drivers), load_adjusted=adjusted)
