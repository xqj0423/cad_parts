import math
from decimal import Decimal

MAX_HOLES = 500
FLOORS = {
    "position_tolerance_mm": 1e-10,
    "diameter_tolerance_mm": 1e-10,
    "volume_tolerance_mm3": 1e-9,
}


def effective_tolerances(spec):
    if "version" in spec:
        return {k: v for k, v in spec.items() if "_tolerance_" in k}
    return {k: max(spec[k], floor) for k, floor in FLOORS.items()}


def _delta(a, b):
    # Subtract the reported decimal values before rounding back to a float.
    return float(Decimal(str(a)) - Decimal(str(b)))


def _number(value, field, positive=False):
    if (
        type(value) not in (float, int)
        or abs(value) > 1e15
        or not math.isfinite(value)
        or (positive and value <= 0)
    ):
        raise ValueError(f"invalid {field}")
    return value


def _keys(obj, required):
    if not isinstance(obj, dict) or set(obj) != set(required):
        raise ValueError(f"expected exactly these fields: {', '.join(required)}")
