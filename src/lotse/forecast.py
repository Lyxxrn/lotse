"""Reality factor and forecast. Pure functions: no clock, no database."""

from statistics import quantiles


def reality_factor(planned: list[float], actual: list[float]) -> float:
    """How much of the planned time really happened: 0.6 means 60 %."""
    if len(planned) != len(actual):
        raise ValueError("planned and actual need one value per week")
    if sum(planned) <= 0:
        raise ValueError("need at least one week with planned hours")
    return sum(actual) / sum(planned)


def forecast_span(
    planned: list[float], actual: list[float], next_planned: float
) -> tuple[float, float]:
    """The likely range of real hours for next_planned, from 10th to 90th percentile."""
    ratios = [a / p for p, a in zip(planned, actual, strict=True) if p > 0]
    if len(ratios) < 2:
        point = reality_factor(planned, actual) * next_planned
        return point, point
    # "inclusive" stays within the observed ratios; the default extrapolates
    # beyond them when there are only a few weeks.
    cuts = quantiles(ratios, n=10, method="inclusive")
    return cuts[0] * next_planned, cuts[-1] * next_planned
