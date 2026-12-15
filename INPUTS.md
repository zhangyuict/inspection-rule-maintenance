# Input specification for study mode

Place the seven tables below under one input root. Each follows the CSV schema in [README.md](README.md). The file names, score names and block identifiers matter. Names resolve cost ties and block identifiers determine the repeated splits. The public data sources below describe the underlying images. They do not supply the study's frozen scores. Obtain third-party materials from their providers subject to their terms. No detector-training data are read by these scripts.

| Relative path | Rule letters in order | Score columns |
|---|---|---|
| `industrial/scores.csv` | a retains the loss-pattern limit, b the gain-pattern limit | DINO, CLIP, Local × both, loss, gain |
| `coins/mint.csv` | a waives partial erasure, b pressure | Local, DINO, CLIP × strict, a, b, knn |
| `coins/wear.csv` | a waives dirt, b oxidation, c damage | Local, DINO, CLIP × strict, a, b, c, knn |
| `grades/cgg_clean.csv` | a, b, c as below | DINO, CLIP, RGB × side, top, pair |
| `grades/mango.csv` | a, b, c as below | DINO, CLIP, RGB × tight, context |
| `grades/cgg_clean_rich.csv` | Same rows and rules as cgg_clean | Each guava view plus three extra readouts per view |
| `grades/mango_rich.csv` | Same rows and rules as mango | Each mango view plus three extra readouts per view |

Use the exact combinations shown, e.g. `s_Local_knn`, `s_DINO_pair` and `s_CLIP_context`. Each order has a pair of pass flags, for example `old_a` and `new_a`. Fruit grades in descending quality are A, B, C and R. Order a expands A to AB, b expands A to ABC and c expands AB to ABC. The base scores are expected grade with the four weights 0, 1, 2 and 3. For each view, append `NotA`, `CR` or `R` directly to the base column name for the probabilities outside A, AB or ABC, respectively. These fields reuse the same fitted head for that view. An example of the last form is `s_CLIP_contextR`.

A PCB item is a crop with its paired template. Coin items are inspection images. The guava item combines two views and the mango item uses a known box. Keep repeated views or crops together with their original blocks. The alternative fruit partitions sort blocks by the SHA-256 digest of `grouped-SEED|BLOCK` in UTF-8 with decimal seeds 0 through 24. The nearest nonempty proper block prefix to half the item count defines the first group, with ties going to the shorter prefix. Each group serves once as the calibration set.

## Upstream sources

* [DeepPCB, pinned source](https://github.com/tangsanli5201/DeepPCB/tree/08e98c4db5922613fb97176eb3d6497d48260cb1)
* [CoinDefect6k, version 1.0.0](https://doi.org/10.5281/zenodo.18773634)
* [Crystal Guava Grading 1000, version 1](https://doi.org/10.17632/y6msnrhz3j.1)
* [Mango-YOLO, pinned source](https://github.com/nhasanati/Mango-YOLO/tree/40ad503d265fc041d07b0da539301cd5182ae546)

Study mode assumes matching score columns and preparation. The parser checks the common schema and separation of blocks. It does not authenticate a file against a historical archive. Compare the emitted digests with the approved input version before interpreting newly generated tables.

See [preparation details](PREPARATION.md) for upstream processing, reference counts and [seven input digests](study.sha256).
