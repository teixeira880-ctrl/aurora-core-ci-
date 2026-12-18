from decimal import Decimal
import json
import time

def concrete_volume(area_m2, thickness_cm, extra_percent=0):
    area = Decimal(str(area_m2))
    thickness = Decimal(str(thickness_cm))
    extra = Decimal(str(extra_percent))

    if not all(x.is_finite() for x in (area, thickness, extra)):
        raise ValueError("Invalid numerical values")

    if area <= 0 or thickness <= 0 or extra < 0:
        raise ValueError("Invalid dimensions or margin")

    base = area * thickness / Decimal("100")
    total = base * (1 + extra / Decimal("100"))

    return {
        "engine": "Aurora Compute",
        "operation": "concrete_volume",
        "base_volume_m3": str(base),
        "total_volume_m3": str(total),
        "extra_percent": str(extra),
        "method": "deterministic_decimal",
        "llm_required": False
    }

if __name__ == "__main__":

    start = time.perf_counter()

    result = concrete_volume(240, 18, 7)

    assert Decimal(result["total_volume_m3"]) == Decimal("46.224")

    elapsed = (time.perf_counter() - start) * 1000

    result["elapsed_ms"] = round(elapsed, 4)

    print(json.dumps(result, indent=2))
    print("RESULT: PASS")
