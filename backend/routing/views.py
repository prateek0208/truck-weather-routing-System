import json
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import geo, planner
from .services import geocoding
from .services.errors import UpstreamError

ALLOWED_INTERVALS = (10, 25, 50)


class InputError(ValueError):
    pass


def _bad(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _place(obj, name):
    try:
        lat, lon = float(obj["lat"]), float(obj["lon"])
    except (KeyError, TypeError, ValueError):
        raise InputError(f"{name} needs numeric lat and lon.")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise InputError(f"{name} coordinates are out of range.")
    return {"lat": lat, "lon": lon, "label": str(obj.get("label", ""))[:200]}


def validate(body):
    origin, destination = _place(body.get("origin"), "origin"), _place(body.get("destination"), "destination")
    if geo.haversine_mi((origin["lat"], origin["lon"]), (destination["lat"], destination["lon"])) < 1:
        raise InputError("Origin and destination are too close together.")
    try:
        departure = datetime.fromisoformat(str(body["departure"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        raise InputError("departure must be an ISO-8601 date/time.")
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    departure = departure.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    if departure < now - timedelta(hours=24) or departure > now + timedelta(days=14):
        raise InputError("Departure must be within the last 24 hours and the next 14 days (forecast range).")
    try:
        load_lb = float(body["load_lb"])
    except (KeyError, TypeError, ValueError):
        raise InputError("load_lb must be a number.")
    if not (0 <= load_lb <= 150000):
        raise InputError("load_lb must be between 0 and 150,000.")
    interval = body.get("interval_miles", 25)
    if interval not in ALLOWED_INTERVALS:
        raise InputError("interval_miles must be 10, 25 or 50.")
    demo = bool(body.get("demo_storm", False))
    if demo and not settings.ALLOW_DEMO_STORM:
        raise InputError("The simulated storm option is disabled on this server.")
    return {"origin": origin, "destination": destination, "departure": departure,
            "load_lb": load_lb, "interval_miles": interval, "demo_storm": demo}


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


@require_GET
def geocode(request):
    try:
        return JsonResponse({"results": geocoding.search(request.GET.get("q", ""))})
    except UpstreamError as exc:
        return _bad(str(exc), 502)


@csrf_exempt
@require_POST
def plan(request):
    try:
        body = json.loads(request.body or b"{}")
        params = validate(body)
    except json.JSONDecodeError:
        return _bad("Request body must be JSON.")
    except InputError as exc:
        return _bad(str(exc))
    try:
        return JsonResponse(planner.plan_trip(**params))
    except UpstreamError as exc:
        return _bad(str(exc), 502)
