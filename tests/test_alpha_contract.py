"""The shared Krippendorff's alpha adapter contract (lacing#115)."""

import math

import pytest

from lacing.quality import krippendorff_alpha
from lacing.testing.alpha_contract import check_alpha_adapter


def test_lacing_itself_meets_its_contract():
    check_alpha_adapter(lambda rows, level: krippendorff_alpha(rows, distance=level))


def test_an_adapter_that_takes_nan_for_missing_runs_the_same_contract():
    def alpha(rows, level):
        return krippendorff_alpha(rows, distance=level)  # nan is missing for lacing too

    check_alpha_adapter(alpha, missing=math.nan)


def test_an_adapter_for_some_levels_only_is_checked_on_those():
    check_alpha_adapter(
        lambda rows, level: krippendorff_alpha(rows, distance=level),
        levels=("nominal", "interval"),
    )


def test_the_unweighted_pair_mean_is_not_alpha_and_the_contract_says_so():
    """The pre-#116 shortcut: a pairwise mean over annotator pairs, wrong with missing data."""

    def pair_mean(rows, level):
        from itertools import combinations

        obs = n = 0
        values = [v for r in rows for v in r if v is not None]
        for a, b in combinations(range(len(rows)), 2):
            for x, y in zip(rows[a], rows[b]):
                if x is not None and y is not None:
                    obs += x != y
                    n += 1
        if n == 0:
            return 1.0
        p_e = 1 - sum((values.count(v) / len(values)) ** 2 for v in set(values))
        return 1.0 - (obs / n) / p_e if p_e else 1.0

    with pytest.raises(AssertionError, match="worked example"):
        check_alpha_adapter(pair_mean, levels=("nominal",))


def test_an_adapter_with_the_wrong_ordinal_metric_is_caught():
    def wrong(rows, level):
        return krippendorff_alpha(
            rows, distance="interval" if level == "ordinal" else level
        )

    with pytest.raises(AssertionError, match="ordinal"):
        check_alpha_adapter(wrong)


def test_an_adapter_that_counts_a_lonely_unit_is_caught():
    def lonely_counts(rows, level):
        # imputes a missing rating as 0: single-rated units then add disagreement
        filled = [[0 if v is None else v for v in row] for row in rows]
        return krippendorff_alpha(filled, distance=level)

    with pytest.raises(AssertionError):
        check_alpha_adapter(lonely_counts, levels=("nominal",))


def test_the_oracle_agrees_where_it_is_installed():
    """Opt-in: the GPL ``krippendorff`` package is never a dependency, only an oracle."""
    np = pytest.importorskip("numpy")
    kd = pytest.importorskip("krippendorff")
    rng = np.random.default_rng(115)
    for _ in range(50):
        data = rng.integers(1, 5, size=(3, 9)).astype(float)
        data[rng.random(data.shape) < 0.15] = np.nan
        for u in range(9):
            if np.sum(~np.isnan(data[:, u])) < 2:
                data[:2, u] = rng.integers(1, 5, size=2)
        rows = [[None if np.isnan(v) else float(v) for v in r] for r in data]
        for level in ("nominal", "ordinal", "interval"):
            assert krippendorff_alpha(rows, distance=level) == pytest.approx(
                float(kd.alpha(reliability_data=data, level_of_measurement=level)),
                abs=1e-9,
            )
