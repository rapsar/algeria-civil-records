# Layout detection before splitting

Heron and Kraken were run directly on the four original two-page JPEG scans, without midpoint crops, image enhancement or deskew. Both ran on CPU using their cached weights and the same settings as the single-page layout trial. Output coordinates refer to the original scan pixels. The four source scan checksums and eight existing OCR crop checksums were verified unchanged; no OCR was rerun.

| Scan | Heron detections | Kraken lines | Kraken main regions |
| --- | ---: | ---: | --- |
| 0604 | 20 | 35 | Separate title sheet and right manuscript page |
| 0605 | 20 | 51 | Separate left and right manuscript pages |
| 0606 | 21 | 58 | One main region spanning both pages |
| 0607 | 25 | 60 | One main region spanning both pages |

Total measured inference time excluding loading: Heron 1.80 seconds; Kraken 61.32 seconds. Tiny extra regions include page numbers and artifacts, so the table describes main regions rather than total region counts.

Visual inspection favors Kraken for manuscript line coverage. It finds marginal notes and signatures and follows the main text on both sides. However, its regions alone do not reliably separate a spread: the main region on 0606 has box [683, 415, 3723, 2603], and on 0607 [668, 422, 3723, 2645]. Both cross the gutter. Heron produces large picture boxes across the spread and misses much of the right-hand main text on 0607 at threshold 0.35. This experiment does not establish OCR accuracy.

Recommended next experiment: group Kraken line polygons into two horizontal clusters, propose padded content frames, and visually review assignments for marginal notes near the gutter. Neither model is a physical page-edge detector, and the existing midpoint need not be the final separator. Do not use the union of all full-scan Kraken regions as an individual page crop.

## Artifacts

Under `data/registers/oran-1837-death-pilot/layout/full-scans/`:

- `comparison-0604.jpg` through `comparison-0607.jpg`: Heron left, Kraken right.
- `comparison-all.jpg`: all four comparisons, ordered by scan number.
- `heron/overview.jpg` and `kraken/overview.jpg`: detector contact sheets.
- Detector folders contain complete per-scan JSON, model provenance and annotated previews; `comparison.json` records timing, detection counts and Kraken region bounds.

## Reproduce

```sh
HF_HUB_OFFLINE=1 ../../work/.layout-venv/bin/python layout.py --detector heron --whole-scans
HF_HUB_OFFLINE=1 ../../work/.layout-venv/bin/python layout.py --detector kraken --whole-scans
```

`--whole-scans` uses a separate output folder and does not overwrite single-page layout results. Existing 19 unit tests passed after adding the option. Previews were inspected for both detectors on all four spreads.

## Line grouping trial

`split_spreads.py` clusters horizontal centers of long Kraken lines (at least 14% of scan width) into two text columns. Short marginal notes do not move these anchors. All detected lines are then assigned to the closer column center. Each group's bounding rectangle is padded by 120 pixels on every side, clipped only to the original scan. This uses neither the old midpoint split nor Kraken's merged regions. The boundary between column centers is an assignment threshold, not a measured physical gutter.

All four spreads produced plausible left/right groups on visual inspection, including 0606 and 0607. Every detected line is included in exactly one group and contained by its proposed crop. Detection misses remain possible. Padding creates some overlap near the gutter and may include a small amount of the facing page. Tiny regions without detected text lines are not used to expand the frame. The title card is therefore framed much more tightly than before.

Results are under `layout/kraken-spread-split/`: `overview.jpg` shows assignments and proposed frames on all four originals; `crops.jpg` shows all eight actual crops; `pages.jsonl` records source coordinates, line assignments, source checksums and matching baseline page IDs. New page IDs keep these outputs separate from prior runs. Coordinates and PNG pixel identity were checked against each source, all original/input checksums stayed unchanged, and 21 unit tests passed. Near-threshold line indices are recorded for review. This trial has not yet been transcribed.

```sh
../../work/.layout-venv/bin/python split_spreads.py
../../work/.venv/bin/python transcribe.py --model churro8 --page-manifest data/registers/oran-1837-death-pilot/layout/kraken-spread-split/pages.jsonl
```

The OCR command requires Terminal for Metal access. The default review command does not include experimental manifests; compare to the baseline through each crop's `framing.baseline_page_id`.

### Completed CHURRO 8-bit run

All eight full-scan-derived crops now have matching CHURRO 8-bit outputs. Input checksums were checked and the model revision, conversion receipt, system prompt, token limit and temperature match both earlier eight-page runs. Total inference was 294.18 seconds (4m54s), peak MLX allocation 6.14 GB, with no token-limit or high-repetition flags. Baseline midpoint crops took 319.99 seconds, peak 6.07 GB; midpoint-then-framing took 331.30 seconds, peak 6.10 GB. Most of the speed gain over baseline comes from the tighter title-card crop: 13.75 versus 29.37 seconds. Handwritten pages total roughly 280 versus 291 seconds.

The outcome remains mixed. On 0607 right, the complete ending now includes `nous avons fait avec le Sous-Inspecteur de Police / Joseph Abraham, qui nous a servi d'interprète.` This restores text omitted by the earlier midpoint-then-framing run and agrees better with the source image. The original midpoint transcription also contained Joseph Abraham.

There are serious regressions elsewhere: 0604 right changes the domicile clause to `du soir, est décidé en leur dernier déjeuner, maison sous`; 0606 right repeatedly changes Oran to Oyonnax in both description and body. 0605 left omits `gendre du décédé` from the schoolteacher line, which both earlier readings included. The output also continues to invent XML descriptions and dates, such as Paris/1839 for 0605 right. Better framing is not proof of better transcription accuracy; do not replace the baseline wholesale.

The complete three-way comparison is in `layout/kraken-spread-split/ocr-comparison.html` and `.txt`, with measurements and output paths in `.json`. `churro8-latest.txt` contains only this latest run's raw XML, grouped by page. No default preprocessing or publication status was changed.
