"""The contract every Krippendorff's alpha adapter must meet (lacing#115).

:func:`lacing.quality.krippendorff_alpha` is the fleet's one implementation. A package that
keeps its own front door for it (a different default level, a numpy input, no raise on
degenerate data) writes an **adapter** over it and proves the adapter honest by running
:func:`check_alpha_adapter` in its own tests::

    from lacing.testing.alpha_contract import check_alpha_adapter

    def test_my_alpha_meets_the_contract():
        check_alpha_adapter(lambda rows, level: my_alpha(rows, level=level))

What the contract pins is what must not differ between adapters: the number for a given
rating matrix and level, with missing ratings handled as Krippendorff (2011) does. What an
adapter may choose for itself (its default level, what it returns when no unit has two
ratings, its input container) is outside it: write a test of your own that pins it.
"""

from __future__ import annotations

import random
from typing import Any, Callable, Sequence

AlphaAdapter = Callable[[list, str], float]
"""``alpha(rows, level) -> float``: ``rows`` is one list per rater, one entry per unit,
``missing`` where a rater did not rate the unit; ``level`` is a lacing level name."""

LEVELS = ("nominal", "ordinal", "interval", "ratio")

# Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability", section C: four
# observers, twelve units, missing ratings; the canonical value at each level.
_K2011 = [
    [1, 2, 3, 3, 2, 1, 4, 1, 2, None, None, None],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, None, 3],
    [None, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, None],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, None],
]
_K2011_ALPHA = {"nominal": 0.743, "ordinal": 0.815, "interval": 0.849, "ratio": 0.797}


def _with_missing(rows: Sequence[Sequence[Any]], missing: Any) -> list:
    return [[missing if v is None else v for v in row] for row in rows]


def check_alpha_adapter(
    alpha: AlphaAdapter,
    *,
    levels: Sequence[str] = LEVELS,
    missing: Any = None,
    trials: int = 25,
    seed: int = 115,
) -> None:
    """Assert that ``alpha`` computes Krippendorff's alpha as lacing does, or raise
    ``AssertionError`` naming the case.

    Args:
        alpha: The adapter under test, ``alpha(rows, level) -> float``.
        levels: The levels the adapter supports (default: all four).
        missing: What the adapter takes as a missing rating (``None``, or ``float("nan")``).
        trials: Random matrices compared against :func:`lacing.quality.krippendorff_alpha`.
        seed: Seed of those matrices.
    """
    from lacing.quality import krippendorff_alpha

    for level in levels:
        # 1. Krippendorff's 2011 worked example (missing data, every level).
        got = alpha(_with_missing(_K2011, missing), level)
        assert round(got, 3) == _K2011_ALPHA[level], (
            f"{level}: Krippendorff (2011) worked example is "
            f"{_K2011_ALPHA[level]}, the adapter gave {got!r}"
        )
        # 2. Perfect agreement is 1.
        agree = _with_missing([[1, 2, 3, 3], [1, 2, 3, 3]], missing)
        assert alpha(agree, level) == 1.0, f"{level}: perfect agreement must be 1.0"
        same = _with_missing([[2, 2, None], [2, 2, 2]], missing)
        assert alpha(same, level) == 1.0, (
            f"{level}: every rating the same value is perfect agreement, 1.0 (not NaN)"
        )
        # 3. A unit rated once carries no information: appending one changes nothing.
        lonely = _with_missing([row + [None] for row in _K2011], missing)
        lonely[0][-1] = 5
        assert alpha(lonely, level) == _approx(
            alpha(_with_missing(_K2011, missing), level)
        ), f"{level}: a unit with a single rating must not change alpha"

    # 4. Random matrices with missing ratings agree with lacing to rounding error.
    rng = random.Random(seed)
    for t in range(trials):
        raters, units = rng.randint(2, 4), rng.randint(4, 10)
        rows = [[rng.randint(1, 4) for _ in range(units)] for _ in range(raters)]
        for row in rows:
            for u in range(units):
                if rng.random() < 0.2:
                    row[u] = None
        for u in range(
            units
        ):  # every unit pairable, so no adapter edge convention applies
            if sum(r[u] is not None for r in rows) < 2:
                rows[0][u], rows[1][u] = rng.randint(1, 4), rng.randint(1, 4)
        for level in levels:
            want = krippendorff_alpha(rows, distance=level)
            got = alpha(_with_missing(rows, missing), level)
            assert got == _approx(want), (
                f"trial {t}, {level}: lacing gives {want!r}, the adapter {got!r}"
            )


class _approx:
    """``==`` to within 1e-9, without importing pytest into a library module."""

    def __init__(self, value: float, tol: float = 1e-9):
        self.value, self.tol = value, tol

    def __eq__(self, other: object) -> bool:
        return isinstance(other, (int, float)) and abs(other - self.value) <= self.tol

    def __repr__(self) -> str:
        return f"{self.value!r} ± {self.tol}"
