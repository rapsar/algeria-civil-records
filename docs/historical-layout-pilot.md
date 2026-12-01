# CPU layout pilot

Ran Docling Heron and Kraken's bundled default BLLA detector on all eight existing single-page crops. These are detection previews, not new OCR inputs or verified act boundaries. Originals and input crop checksums were unchanged after both runs.

| Detector | Pages | Inference time, excluding loading | Output |
| --- | ---: | ---: | --- |
| Heron | 8 | 2.49 seconds | Classified rectangular blocks |
| Kraken | 8 | 41.06 seconds | Line polygons, baselines and regions |

Visual inspection favors Kraken for this handwriting. It follows manuscript lines, marginal names and many signatures. Some decorative marks are included, and coverage still requires manual review. Heron identifies larger text blocks but creates overlapping detections and labels some handwriting/signatures and full-page areas as pictures. Neither detector identifies complete civil acts reliably from this experiment.

Suggested next experiment: use Kraken regions with generous padding to frame the page content, preserving marginal notes and signatures, then compare CHURRO against the current inputs. Detection alone does not establish an OCR accuracy improvement. Do not discard Heron picture regions automatically.

## Results

Within `data/registers/oran-1837-death-pilot/layout/`:

- `comparison-first-page.jpg`: Heron left, Kraken right, first handwritten page.
- `heron/overview.jpg`, `kraken/overview.jpg`: all eight pages.
- Detector subfolders contain per-page JSON in original pixel coordinates, annotated JPEGs and a timing summary. Preview numbers are detector indices, not verified reading order.

## Reproduce

Use the separate CPU environment to avoid changing the MLX OCR environment:

```sh
../../work/.layout-venv/bin/python layout.py --detector heron
../../work/.layout-venv/bin/python layout.py --detector kraken
```

Dependencies are in `requirements-layout.txt`. This run used Python 3.9, torch 2.8.0, transformers 4.57.6 and Kraken 6.0.3. Heron uses confidence threshold 0.35; Kraken uses its bundled defaults. Model revision/checksum and runtime versions are recorded in the JSON. `layout.py` explicitly loads Kraken's bundled model to avoid its Python 3.9 resource-loading issue. All inference ran on CPU, with four PyTorch threads.

## Padded framing trial

`frame_pages.py` creates lossless PNG frames from the union of all Kraken detections, padded by 120 original pixels on each side and clipped to the existing page crop. It preserves small detections, including page numbers, rather than risk removing handwriting. Left-page frames consequently retain some extra blank space. No deskew, contrast adjustment or resizing is added. Frames receive separate content-derived page IDs, parent-page references and coordinates in both parent crop and EXIF-corrected source scan.

All eight frames were generated and visually inspected. The existing 19 unit tests passed. CHURRO execution in the app remains blocked by `No Metal device available`; run in Terminal:

```sh
../../work/.venv/bin/python transcribe.py --model churro8 --page-manifest data/registers/oran-1837-death-pilot/layout/kraken-framed/pages.jsonl
```

For a first-handwritten-page smoke test, append `--page-id 3c24577af7bc4b68331d6d23`. Outputs use the normal `transcriptions/churro8` folder with the separate framed page IDs. The default review command still targets the original `pages.jsonl`; it does not compare the experimental frames automatically. Compare new readings to existing readings through `framing.parent_page_id` before selecting a new default.

### Completed OCR comparison

All eight framed readings are present. Matching input checksums, source revision, prompt and conversion receipts were checked against the baseline. Original crops took 319.99 seconds total, versus 331.30 seconds framed, excluding loading. Peak MLX allocation was 6.07 versus 6.10 GB. Neither run triggered the existing token-limit or high-repetition flags.

The readings are mixed; there is no verified-reference accuracy score. On 0604 right, the framed output changes `perroquier` to `perruquier` and `acte de dix` to `acte de décès`. On 0605 left, it changes `El Rancoui` to `El Kanoui`, but changes other personal details too. These examples warrant manual checking rather than accepting every changed reading.

A clear regression is visible on 0607 right: the framed output omits `Joseph Abraham` and compresses the last interpreter clause to `nous avons fait avec le Sor Interprète.` The original framed image still visibly contains `Joseph Abraham, qui nous a servi d'interprète`; the earlier unframed reading included it. Thus this loss happened during recognition, not cropping. The framed 0605 right reading also invents a Prud'hommes Court/Paris/1878 description; generated XML descriptions and dates remain unreliable.

Keep the existing OCR baseline for now. Kraken framing remains a useful visual preprocessing candidate, but this pilot does not establish a consistent transcription improvement. Side-by-side complete raw outputs are in `layout/kraken-framed/comparison.html`, with plain text in `comparison.txt` and timing/provenance paths in `comparison.json`.
