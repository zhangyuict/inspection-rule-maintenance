"""Cost screens for a fixed candidate under an acceptance-rule relaxation.

Use integer monetary units. Release sets contain *identities*, never labels.
See BOUNDS.md for the assumptions, examples and interpretation.
"""
from dataclasses import dataclass
from math import inf, isfinite
from typing import Optional


@dataclass(frozen=True)
class Retention:
    position: Optional[int]
    released: Optional[int]
    saving_floor: Optional[int]
    block_switch: bool


@dataclass(frozen=True)
class Ceilings:
    separate: Optional[int]
    shared: Optional[int]
    curve: tuple  # (candidate misses, maximum gross savings) pairs
    certificate: tuple  # at most two incumbent prefix lengths

    def possible(self, fee):
        """Could some one assignment permit a compliant, strictly cheaper switch?"""
        _amount("fee", fee)
        return self.shared is not None and self.shared > fee


def _amount(name, value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")


def retention(old_failures, challenger, menu, fee, *, reject_cost=100):
    """Pick the first largest qualifying release set in a preordered menu.

    This screen needs neither the number nor the identities of revised failures.
    Include the empty release set if always rejecting is admissible. An absent
    witness returns None in the first three fields and leaves the switch open.
    """
    _amount("fee", fee)
    _amount("reject_cost", reject_cost, 1)
    proposed = set(challenger)
    forbidden = set(old_failures) - proposed
    largest, position = -1, None
    for index, release in enumerate(menu):
        releases = set(release)
        if len(releases) > largest and forbidden.isdisjoint(releases):
            position, largest = index, len(releases)
    if position is None:
        return Retention(None, None, None, False)
    floor = (largest - len(proposed)) * reject_cost + fee
    return Retention(position, largest, floor, floor >= 0)


def _prefixes(scores, old, proposal, sizes):
    """Yield (size, X, Y) at legal boundaries, including reject-all."""
    allowed = None if sizes is None else set(sizes)
    if allowed is not None:
        if 0 not in allowed or any(type(i) is not int or i < 0 for i in allowed):
            raise ValueError("prefix_sizes must contain 0 and only nonnegative integers")
        allowed.remove(0)
    yield 0, 0, 0
    order = sorted(range(len(scores)), key=scores.__getitem__)
    x = y = 0
    for length, index in enumerate(order, start=1):
        if index in old:
            if index in proposal:
                x += 1
            else:
                y += 1
        if length < len(order) and scores[index] == scores[order[length]]:
            continue
        if allowed is None:
            yield length, x, y
        elif length in allowed:
            allowed.remove(length)
            yield length, x, y
    if allowed:
        raise ValueError("prefix_sizes contains an unreachable length or splits a tie")


def _certificate(rows, peak, p, m, a, first, last, k, d):
    """Intersect intervals for a strict win at a fee equal to the peak."""
    largest_lower = smallest_upper = None
    for i, x, y in rows:
        # The necessary excess J-h is at least s for a feasible prefix.
        s = (peak - d * (p - i)) // k + 1
        lower = max(first, a + 1 - y) if y < s else first
        upper = min(last, max(m + x - a - 1, (m + x - s) // 2))
        if min(m, x + y) <= a:
            upper = min(upper, min(m, x + y) - s)
        if lower > upper:
            return (i,)
        # For tied endpoints take the longest prefix on the lower side
        # and the shortest on the upper side. Certificates need not be unique.
        if largest_lower is None or lower >= largest_lower[0]:
            largest_lower = (lower, i)
        if smallest_upper is None or upper < smallest_upper[0]:
            smallest_upper = (upper, i)
    if largest_lower[0] <= smallest_upper[0]:
        raise ArithmeticError("inconsistent peak and certificate")
    return (largest_lower[1], smallest_upper[1])


def ceilings(scores, old_failures, challenger, remaining, limit, *,
             miss_cost=100, reject_cost=100, prefix_sizes=None):
    """Compute separate and sharp shared ceilings for one incumbent ordering.

    Scores are indexed from zero. Lower values pass, ties move together.
    'remaining' is the number of revised failures among the original failures.
    'limit' is an integer miss allowance. Restrict admissible release lengths
    via prefix_sizes if desired. The default includes all realizable cutoffs.
    An impossible challenger returns None for each bound, with empty tuples.
    """
    for label, value in (("miss_cost", miss_cost), ("reject_cost", reject_cost)):
        _amount(label, value, 1)
    _amount("remaining", remaining)
    _amount("limit", limit)
    values = tuple(scores)
    if any(not isfinite(v) for v in values):
        raise ValueError("scores must be finite")
    old, proposal = set(old_failures), set(challenger)
    n = len(values)
    if any(type(j) is not int or not 0 <= j < n for j in old | proposal):
        raise ValueError("item identities must be zero-based score indices")
    if not limit <= remaining <= len(old):
        raise ValueError("require 0 <= limit <= remaining <= number of old failures")
    rows = tuple(_prefixes(values, old, proposal, prefix_sizes))
    m, a, p = remaining, limit, len(proposal)
    first, last = max(0, m - len(old - proposal)), min(a, len(old & proposal))
    if first > last:
        return Ceilings(None, None, (), ())

    d, k = reject_cost, reject_cost + miss_cost
    separate = inf
    # A prefix with J > a at any feasible h does not constrain the separate
    # bound. Otherwise J-h is nonincreasing and its maximum occurs at first.
    # J = min(D, h+Y, E-h). Its maximum on H is min(D, last+Y, E-first)
    # because D <= (E+Y)/2, so the two sloping terms can both reach D.
    phi_d, phi_y, phi_e = ([inf] * (2 * n + 1) for _ in range(3))
    for i, x, y in rows:
        D, E = min(m, x + y), m + x
        if min(D, last + y, E - first) <= a:
            j = min(first, x) + min(m - first, y)
            separate = min(separate, d * (p - i) + k * (j - first))
        for phi, z in ((phi_d, D), (phi_y, y), (phi_e, E)):
            phi[z] = min(phi[z], k * z - d * i)
    for phi in (phi_d, phi_y, phi_e):
        for z in range(1, len(phi)):
            phi[z] = min(phi[z], phi[z - 1])

    curve = tuple((h, d * p + min(phi_d[a] - k * h, phi_y[a - h],
                                  phi_e[a + h] - 2 * k * h))
                  for h in range(first, last + 1))
    peak = max(value for _, value in curve)
    support = _certificate(rows, peak, p, m, a, first, last, k, d)
    return Ceilings(separate, peak, curve, support)
