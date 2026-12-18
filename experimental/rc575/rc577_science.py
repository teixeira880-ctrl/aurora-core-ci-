"""Exact operations on the interpolating polynomial of rational samples."""
from fractions import Fraction
from math import factorial

MAX_SAMPLES = 12
MAX_BITS = 128


def rational(value):
    if type(value) not in (int, Fraction):
        raise ValueError("samples and coordinates must use exact rational numbers")
    result = Fraction(value)
    if max(result.numerator.bit_length(), result.denominator.bit_length()) > MAX_BITS:
        raise ValueError("rational coordinate or sample exceeds the supported size")
    return result


def _basis(nodes, index):
    root = nodes[index]
    coefficients = [Fraction(1)]
    for other in nodes:
        if other == root:
            continue
        scale = root - other
        next_coefficients = [Fraction(0)] * (len(coefficients) + 1)
        for power, coefficient in enumerate(coefficients):
            next_coefficients[power] -= coefficient * other / scale
            next_coefficients[power + 1] += coefficient / scale
        coefficients = next_coefficients
    return coefficients


def interpolate(nodes, values):
    if not 2 <= len(nodes) <= MAX_SAMPLES or len(values) != len(nodes):
        raise ValueError("expected two to twelve node/value pairs")
    nodes = tuple(map(rational, nodes))
    values = tuple(map(rational, values))
    if len(set(nodes)) != len(nodes):
        raise ValueError("sample coordinates must be distinct")
    result = [Fraction(0)] * len(nodes)
    for index, value in enumerate(values):
        for power, coefficient in enumerate(_basis(nodes, index)):
            result[power] += value * coefficient
    return result


def evaluate(operation, nodes, values, *, point=None, order=None, bounds=None):
    """Return exact results for supported forms, or abstain with a reason."""
    try:
        if operation == "derivative" and bounds is None:
            if type(order) is not int or not 1 <= order < len(nodes):
                raise ValueError("derivative order outside the interpolation degree")
            point = rational(point)
            coefficients = interpolate(nodes, values)
            value = sum(
                coefficient * (factorial(power) // factorial(power - order)) * point ** (power - order)
                for power, coefficient in enumerate(coefficients) if power >= order
            )
        elif operation == "integral" and point is None and order is None:
            if not isinstance(bounds, (tuple, list)) or len(bounds) != 2:
                raise ValueError("exact integration requires two boundaries")
            low, high = map(rational, bounds)
            value = sum(
                coefficient * (high ** power - low ** power) / power
                for power, coefficient in enumerate(interpolate(nodes, values), start=1)
            )
        else:
            raise ValueError("unsupported operation or conflicting parameters")
    except (TypeError, ValueError) as error:
        return {"status": "abstained", "reason": str(error)}
    return {"status": "exact_interpolant", "value": str(value)}

def evaluate_bounded(operation, nodes, values, *, curvature, tolerance,
                     sample_error=0, point=None, bounds=None):
    """Apply piecewise linear interpolation with a conditional error bound.

    The caller supplies upper bounds on abs(f'') and absolute sample error.
    Both bounds are assumptions about the underlying function.
    """
    try:
        if not 2 <= len(nodes) <= MAX_SAMPLES or len(values) != len(nodes):
            raise ValueError("expected two to twelve node/value pairs")
        samples = sorted(zip(map(rational, nodes), map(rational, values)))
        if any(a == b for (a, _), (b, _) in zip(samples, samples[1:])):
            raise ValueError("sample coordinates must be distinct")
        curvature, tolerance, sample_error = map(rational, (curvature, tolerance, sample_error))
        if min(curvature, tolerance, sample_error) < 0:
            raise ValueError("curvature, tolerance and sample error must be nonnegative")
        first, last = samples[0][0], samples[-1][0]
        if operation == "derivative" and bounds is None:
            point = rational(point)
            if not first <= point <= last:
                raise ValueError("point lies outside the sample interval")
            for (a, ya), (b, yb) in zip(samples, samples[1:]):
                if a <= point <= b:
                    value = (yb - ya) / (b - a)
                    error = (curvature * ((point - a) ** 2 + (b - point) ** 2) / 2
                             + 2 * sample_error) / (b - a)
                    break
        elif operation == "integral" and point is None:
            if not isinstance(bounds, (tuple, list)) or len(bounds) != 2:
                raise ValueError("integration requires two boundaries")
            start, end = map(rational, bounds)
            low, high = sorted((start, end))
            if not first <= low <= high <= last:
                raise ValueError("integration limits lie outside the sample interval")
            value = error = Fraction(0)
            for (a, ya), (b, yb) in zip(samples, samples[1:]):
                left, right = max(a, low), min(b, high)
                if left >= right:
                    continue
                x, y = left - a, right - a
                width = b - a
                value += ya * (y - x) + (yb - ya) * (y**2 - x**2) / (2 * width)
                error += curvature / 2 * (width * (y**2 - x**2) / 2 - (y**3 - x**3) / 3)
                error += sample_error * (right - left)
            if end < start:
                value = -value
        else:
            raise ValueError("unsupported operation or conflicting parameters")
    except (TypeError, ValueError) as error:
        return {"status": "abstained", "reason": str(error)}
    if error > tolerance:
        return {"status": "abstained", "reason": "error bound exceeds tolerance",
                "absolute_error_bound": str(error)}
    return {"status": "bounded_estimate", "value": str(value),
            "absolute_error_bound": str(error)}
