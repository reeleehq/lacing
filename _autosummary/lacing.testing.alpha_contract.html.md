# lacing.testing.alpha_contract

The contract every Krippendorff’s alpha adapter must meet (lacing#115).

[`lacing.quality.krippendorff_alpha()`](lacing.quality.html.md#lacing.quality.krippendorff_alpha) is the fleet’s one implementation. A package that
keeps its own front door for it (a different default level, a numpy input, no raise on
degenerate data) writes an **adapter** over it and proves the adapter honest by running
[`check_alpha_adapter()`](#lacing.testing.alpha_contract.check_alpha_adapter) in its own tests:

```default
from lacing.testing.alpha_contract import check_alpha_adapter

def test_my_alpha_meets_the_contract():
    check_alpha_adapter(lambda rows, level: my_alpha(rows, level=level))
```

What the contract pins is what must not differ between adapters: the number for a given
rating matrix and level, with missing ratings handled as Krippendorff (2011) does. What an
adapter may choose for itself (its default level, what it returns when no unit has two
ratings, its input container) is outside it: write a test of your own that pins it.

### Module Attributes

| [`AlphaAdapter`](#lacing.testing.alpha_contract.AlphaAdapter)   | `rows` is one list per rater, one entry per unit, `missing` where a rater did not rate the unit; `level` is a lacing level name.   |
|-----------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`check_alpha_adapter`](#lacing.testing.alpha_contract.check_alpha_adapter)(alpha, \*[, levels, ...])   | Assert that `alpha` computes Krippendorff's alpha as lacing does, or raise `AssertionError` naming the case.   |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|

### lacing.testing.alpha_contract.AlphaAdapter

`rows` is one list per rater, one entry per unit,
`missing` where a rater did not rate the unit; `level` is a lacing level name.

* **Type:**
  `alpha(rows, level) -> float`

alias of `Callable`[[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### lacing.testing.alpha_contract.check_alpha_adapter(alpha, `*`, levels=('nominal', 'ordinal', 'interval', 'ratio'), missing=None, trials=25, seed=115)

Assert that `alpha` computes Krippendorff’s alpha as lacing does, or raise
`AssertionError` naming the case.

* **Parameters:**
  * **alpha** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`float`](https://docs.python.org/3/builtins/functions.html#float)]) – The adapter under test, `alpha(rows, level) -> float`.
  * **levels** ([`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The levels the adapter supports (default: all four).
  * **missing** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – What the adapter takes as a missing rating (`None`, or `float("nan")`).
  * **trials** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Random matrices compared against [`lacing.quality.krippendorff_alpha()`](lacing.quality.html.md#lacing.quality.krippendorff_alpha).
  * **seed** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Seed of those matrices.
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)
