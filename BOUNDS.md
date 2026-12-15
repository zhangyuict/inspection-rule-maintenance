# Checking a proposed detector switch

`bounds.py` implements two checks for one fixed challenger on a fixed batch. Both assume every item that fails the revised rule also failed the original rule. An item that becomes eligible stays in the batch and incurs a false-rejection cost if rejected. The checks require predictions for both systems, on the same items. They give no guarantee for a later batch.

Use Python 3.9 or newer and the standard library. Run the synthetic checks from this folder.

```sh
python3 -B -m unittest -v test_bounds
```

All prices and outputs are **integer amounts** in one common monetary unit. The defaults assign 100 to a false rejection and 100 to a missed failure. An equivalent representation of a 1.2 cost ratio uses `miss_cost=120` and `reject_cost=100`. The fee is the **whole-batch** incremental charge for switching. A tie does not count as a strict saving. The examples below use invented items and scores.

## 1. Screen with original verdicts and release sets

Each action is a set of item identities it releases. Preserve the identities across all sets. The menu may contain different incumbent scores, with any restrictions on deployment imposed before calling the function. If the menu comes from calibration, that stage can use revised calibration verdicts. The screen itself needs no revised verdicts or failure count on the target batch.

```python
from bounds import retention

old_failures = {0, 3}
challenger = {0, 1, 2}
menu = [{0, 1, 2, 3}, {0, 2}, {1, 2}, set()]
answer = retention(old_failures, challenger, menu, fee=100)
assert answer.position == 1
assert answer.released == 2
assert answer.saving_floor == 0
assert answer.block_switch
```

The first action releases item 3, an original failure rejected by the challenger. The next two release no such item. Both release two items, so the first of them wins the tie. The incumbent loses at most one release compared with the challenger, and the fee covers it.

`retention` selects the largest qualifying set and returns its zero-based menu position. For the paper's tie rule, pre-order the menu by revised calibration loss, calibration misses, score name and threshold. Include the empty set if rejecting all is allowed. When no action qualifies, the position, release count and savings floor are `None` and the switch remains open.

Let K denote the number released by the witness and P that of the challenger. The witness misses no more failures and saves at least `reject_cost * (K - P) + fee` relative to switching. A nonnegative floor rules out a strict improvement by the challenger. Both actions could still violate a future compliance check.

## 2. Bound savings with a known remaining failure count

`ceilings` evaluates one incumbent score ordering. Provide a sequence of finite scores, the original failure indices, the release indices of a fixed challenger, the revised failure count and an integer miss limit from zero through that count. Indices refer to the input sequence before sorting. A low score passes. A cutoff releases an entire group of tied scores together.

```python
from bounds import ceilings

scores = [1, 2, 3, 4]
original = {0, 2, 3}
proposal = {2}
result = ceilings(scores, original, proposal, remaining=2, limit=1)
assert result.separate == 100
assert result.shared == 0
assert result.curve == ((0, 0), (1, -100))
assert not result.possible(fee=0)
print(result.certificate)
```

If the challenger misses no failures, the incumbent can release the first three items and tie it. If it misses one, rejecting all beats it by 100. Thus no assignment of the two failures permits a strict win, even at zero charge. Allowing different assignments against different cutoffs gives a ceiling of 100. The shared ceiling uses the same assignment for every incumbent cutoff.

- `curve` lists each feasible challenger miss count and the greatest gross savings attainable against the cheapest compliant incumbent cutoff at that miss count. `shared` is its maximum. Negative values are possible.
- `separate` lets every incumbent cutoff face its own favorable assignment for the challenger. This gives a weaker upper bound.
- `certificate` contains one or two incumbent **release counts** sufficient to certify the shared maximum. Several certificates can work. For tied interval endpoints the routine prefers a longer prefix for the lower endpoint and a shorter one for the upper endpoint.
- An empty feasible range yields `None` for both ceilings, an empty curve and an empty certificate. `possible(fee)` returns false in this case or whenever the shared ceiling is at most the fee. A true result means some assignment permits a compliant strict win. Actual savings and compliance still require revised target verdicts.

By default the incumbent may use every attainable threshold, including both constant decisions. To compare only with allowed thresholds of the same score, supply the set of their target release counts as `prefix_sizes`. It must contain zero and respect ties. For example, `prefix_sizes={0, 2}` in the last example raises the shared ceiling to 100. This comparison concerns a best feasible threshold under each assignment. Use the first screen for a concrete replacement witness across several readouts.

After sorting, the implementation scans the attainable prefixes and three arrays of running minima. The curve, separate ceiling and certificate take linear time and space in the batch size. The tests compare all weak orderings of up to three items, up to renaming, against direct enumeration of failure identities for three cost ratios.
