"""A dangerous item the AI names correctly but files as glass/plastic still gets its verified rule."""

from backend import rules_engine
from backend.services import ai


def norm(items):
    return ai._normalize({"items": items})["items"]


def test_nail_polish_filed_as_glass_goes_to_hazardous():
    out = norm([{"name": "Nail polish bottle", "material": "glass", "category": "glass_bottle_jar",
                 "soiled": "none", "certainty": "clear"}])[0]
    assert out["category"] == "hazardous" and out["bin"] == rules_engine.decide("hazardous")["bin"] == "SPECIAL_DROPOFF"
    assert out["certainty"] == "likely"


def test_lighter_and_propane_tank_guarded_but_empty_paint_can_is_not():
    out = norm([{"name": "Disposable lighter", "category": "rigid_plastic", "soiled": "none", "certainty": "clear"},
                {"name": "Propane tank", "category": "metal", "soiled": "none", "certainty": "clear"},
                {"name": "Empty paint can", "category": "metal", "soiled": "none", "certainty": "clear"},
                {"name": "Glass jar", "category": "glass_bottle_jar", "soiled": "none", "certainty": "clear"}])
    assert [o["category"] for o in out] == ["hazardous", "hazardous", "metal", "glass_bottle_jar"]
