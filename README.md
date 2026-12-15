# Maintenance decisions for visual inspection after acceptance rules change

This software compares four maintenance actions from precomputed scores and tests the limits of a proposed detector change. It runs offline with Python 3.9 or later and its standard library. Keep assertions enabled. The [MIT license](LICENSE) covers this original software and its documentation. The only example records supplied here are synthetic. The software neither downloads nor licenses any third-party data or weights.

## Run the example

From this directory use a fresh output directory for every run.

```sh
python3 -B -S policy.py example.csv --output-dir demo
python3 -B -S -m unittest -v test_policy
python3 -B -S -m unittest -v test_bounds
```

The eight calibration and eight test items in [example.csv](example.csv) were invented to exercise the four actions. Look at `demo/reference.csv`. The old rule accepts two of the test items. The revision accepts three more. With three failures remaining, a 10% cap allows zero misses.

| Action | Selected score and cutoff | False rejections | Misses | Charged loss in cents |
|---|---|---:|---:|---:|
| Old | s_A_base at 1.5 | 3 | 0 | 300 |
| Cut | s_A_base at 2.5 | 2 | 0 | 200 |
| Tune | s_A_alt at 3.5 | 1 | 0 | 100 |
| Open | s_B_base at 4.5 | 0 | 0 | 8 |

The switch saves 92 cents over Tune. Its gross advantage of 100 cents consists of a disadvantage of 100 cents on the old verdicts and a gain of 200 cents from the revised verdicts of the same items. The switch fee is 8 cents. Total savings of 292 cents over Old also include the threshold and readout changes.

For a fixed proposed switch, the independent [bounds module](BOUNDS.md) implements `bounds.retention` for known original failures and `bounds.ceilings` for a known remaining failure count. These functions can be used separately from the CSV workflow.

## Use your scores

```sh
python3 -B -S policy.py scores.csv --output-dir audit
```

Supply a UTF-8 CSV with a header and one row per item. Use scores computed without fitting on either of these two partitions. Other fields such as grade are ignored. Keep confidential inputs and outputs local. The output files include item IDs, block IDs and verdicts. Treat IDs as plain text when inspecting the CSVs.

| Required field | Meaning |
|---|---|
| `id` | Unique, nonempty item identifier |
| `block` | Group held together for splitting and omission checks |
| `split` | `cal` or `test`, both nonempty with disjoint blocks |
| `old_RULE`, `new_RULE` | One or more paired columns. A pass is 1, a failure is 0. A relaxation allows only 00, 01 and 11 |
| `s_FAMILY_READOUT` | One or more finite numeric scores. Family ends at the next underscore. Smaller values favor release |

An item is released if the score is at most the cutoff. The calibration menu contains the midpoints between distinct scores and both constant actions. Tied items enter together. Old minimizes the original cost subject to the original cap. Using the same calibration items and revised rule, Cut varies only the threshold, Tune also permits other scores in the installed family and Open permits all families. This is a reconstructed incumbent. Open pays a fee only when changing families. Cost ties prefer the exact Old action, the installed family, fewer misses, the lexicographically earlier score and the smaller cutoff, in that order. Old itself uses only the last three keys.

The allowance is the floor of the relevant failure count times the cap fraction. Calibration and test allowances are computed separately. The grid crosses caps of 5%, 10%, 20% and 100% with costs of 100 or 120 cents per miss and 0, 1 or 2 cents per item to switch. Each false rejection costs 100 cents. The reference uses 10%, 100 cents and 1 cent per item. Prices represent scenarios. No policy is repaired using test outcomes.

## Interpret the files

* `grid.csv` has 24 rows per rule, including the reference row copied to `reference.csv`. Columns ending in `_fa`, `_fr`, `_ok` and `_loss_cents` record misses, false rejections, cap compliance and loss before fees. `charged_cents` includes the Open fee. Calibration fields begin with `cal_`. `cal_old_new_*` rescores Old with the revised verdicts.
* `four_win` requires a switch from a visual starting action and a compliant Open that strictly beats every compliant Old, Cut, Tune and constant action after fees. A win is `gain` if Tune complies and `restore` otherwise. `restore` alone leaves open whether Old or Cut complies. `three_win` omits the Cut comparator.
* For each adjacent pair, `B_cents` is the earlier loss minus the later loss on original verdicts. Among newly passing items, `u` counts those released only by the later action and `v` counts those released only by the earlier one. `D_cents` equals (100 + miss cost) times (u − v). Gross savings equal B + D. Subtract the switch fee for the final pair to obtain net savings. Check compliance separately.
* `actions.csv` records item releases for each reference comparison. `omit.csv` drops one test block at a time without refitting and recalculates the fee and allowance. `switches.csv` appears only when switches occur. It includes the original-verdict screen and retrospective comparisons to compliant cutoffs on the Tune score, its calibration-feasible subset and the installed family. Oracle costs use test verdicts only for evaluation.
* `inputs.sha256` records digests of the actual inputs. In single-file mode the logical input name is always `scores.csv`.

## Study mode

```sh
python3 -B -S policy.py --study INPUTS --output-dir results
```

This command needs the seven external score tables in [INPUTS.md](INPUTS.md). It runs the four-action analysis, including 25 deterministic group orderings in both directions per fruit order and menu at the reference setting. `partitions.csv` records those fits. `summary.csv`, `paired.csv` and `switch_summary.csv` give descriptive comparisons. Five LaTeX fragments are also generated. Repeated settings and splits reuse images.

With the frozen study inputs, the original grid has 456 rows including 19 reference rows. The 600 regrouped rows yield a total of 1,056 fits. The switch audit has 255 rows across these panels and the block omission check has 1,750. This package starts at frozen scores. Image processing, head fitting, upstream data acquisition and the paper's other experiments are outside this workflow. Exact study reproduction requires access to the matching score files, labels, IDs, grouping and split assignments.
