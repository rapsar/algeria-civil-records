# algeria-archive

A local, review-first Python pipeline for historical French civil registers from Oran, Algeria. Code is MIT licensed; archival images and model weights retain their separate terms.

## Current baseline

Four original ANOM two-page scans have been acquired through public IIIF and tested as eight single pages. Our strongest qualitative baseline so far is **a simple overlapping page split followed by CHURRO 3B with 8-bit weights**. There is no manually verified accuracy benchmark yet. Kraken makes useful line detections and cleaner frames, but tighter framing has produced mixed transcription changes. TrOCR French is useful as an independent line reading; PyLaia Belfort performed poorly on the 30-line pilot.

All model readings remain unverified. No historical people dataset has been published. A page can contain several acts, and an act can continue on the next page.

## Environments and quick start

Project location in the delivered workspace:

```text
/Users/rss367/Documents/Codex/2026-11-25/pro/outputs/algeria-archive
```

Run these once in your Terminal, from the project folder, to select the existing environments:

```bash
cd "/Users/rss367/Documents/Codex/2026-11-25/pro/outputs/algeria-archive"
OCR_PY=../../work/.venv/bin/python
CPU_PY=../../work/.layout-venv/bin/python
```

`OCR_PY` is the Apple Silicon MLX environment. CHURRO and Teklia need Terminal access to Metal; inference from the app sandbox fails before loading weights. `CPU_PY` is the separate PyTorch environment used successfully for Heron, Kraken, TrOCR and PyLaia inference. They require no paid API.

For a fresh installation, create separate environments instead:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-mlx.txt
python3 -m venv .layout-venv
.layout-venv/bin/python -m pip install -r requirements-layout.txt
OCR_PY=.venv/bin/python
CPU_PY=.layout-venv/bin/python
```

MLX requires a compatible Apple Silicon Python/runtime. The delivered OCR environment uses Python 3.13; the CPU experiments use Python 3.9. Requirements files describe the separate dependency sets; the experiment reports record the versions actually tested.

## Preprocessing and transcription routes

| Route | Input and output | Recognition | Status |
| --- | --- | --- | --- |
| Simple split | Two-page scans → midpoint page crops, 160px overlap | CHURRO 8-bit; optional CHURRO 4-bit/BF16 or Teklia 4/8-bit | Current baseline |
| Heron layout | Full scans or existing pages → classified block boxes and preview images | No automatic Heron-to-OCR crop route implemented | Detection comparison only |
| Kraken page framing | Existing midpoint pages → padded outer frame of detected lines/regions | CHURRO or Teklia via experimental manifest | Tested; mixed gains |
| Kraken spread grouping | Original full scans → two groups of line detections → padded page crops | CHURRO or Teklia via experimental manifest | Tested; mixed gains |
| Kraken by-line recognition | Full-scan line polygons/baselines → rectified individual line images | TrOCR French or PyLaia Belfort | Shared 30-line pilot |
| Full-scan recognition | Original two-page scan directly to recognizer | CHURRO or Teklia | Earlier tests were less reliable than single pages |

### 1. Simple split → page transcription

```bash
"$OCR_PY" run.py acquire
"$OCR_PY" run.py prepare
"$OCR_PY" run.py transcribe
"$OCR_PY" run.py review
```

Acquisition is capped at five scans and currently configured for four. It uses explicitly observed pilot manifests and verified local caching, not guessed image filenames. `run.py pilot` combines these four stages.

Preprocessing corrects EXIF orientation, splits at the image midpoint, and extends each crop 80 original pixels across the midpoint: 160 pixels of overlap in total. Crops are full-resolution PNGs with no deskew, contrast adjustment or tight text framing. Original JPEGs remain unchanged. Geometry is configured under `preprocess` in `config.yaml`.

`default_models: [churro8]` means an omitted `--model` runs only CHURRO 8-bit. Other recipes remain explicitly selectable:

```bash
"$OCR_PY" run.py transcribe --model teklia
"$OCR_PY" run.py transcribe --model teklia8
"$OCR_PY" transcribe.py --model churro
"$OCR_PY" transcribe.py --model churro_bf16
```

Keys are `churro` (4-bit), `churro8` (8-bit), `churro_bf16` (original weights), `teklia` (4-bit), and `teklia8` (8-bit). CHURRO and Teklia checkpoints are retained. Legacy LightOnOCR, Qwen and OCRia recipes remain for reading historical results and explicit reproduction; they are not default jobs and missing weights would download again.

For a single-page retry, append `--page-id PAGE_ID` to `transcribe.py`; `--limit 2` selects the title card plus first handwritten page. Re-running the same recipe/input reuses completed readings.

### 2. Heron layout comparison

```bash
"$CPU_PY" layout.py --detector heron --whole-scans
"$CPU_PY" layout.py --detector heron
```

The first command detects on original two-page scans, before any split; the second detects on existing midpoint pages. Outputs are boxes, labels, scores, provenance JSON and annotated JPEGs. Heron does not reliably identify physical page boundaries on this sample: some large picture boxes span both pages, and some handwriting is missed. No automatic Heron crop manifest is produced.

Full-scan previews: `data/registers/oran-1837-death-pilot/layout/full-scans/heron/overview.jpg`. Single-page previews: `layout/heron/overview.jpg` under the same register folder.

### 3. Kraken framing of existing single pages

```bash
"$CPU_PY" layout.py --detector kraken
"$CPU_PY" frame_pages.py --padding 120
"$OCR_PY" transcribe.py --model churro8 \
  --page-manifest data/registers/oran-1837-death-pilot/layout/kraken-framed/pages.jsonl
```

This route starts with the simple midpoint split, then takes the union of Kraken's line and region detections with 120 pixels of padding. It removes some blank space but cannot improve the initial page separation. Previews, crops and the experimental manifest live in `layout/kraken-framed/`.

### 4. Kraken grouping directly from full two-page scans

```bash
"$CPU_PY" layout.py --detector kraken --whole-scans
"$CPU_PY" split_spreads.py --padding 120
"$OCR_PY" transcribe.py --model churro8 \
  --page-manifest data/registers/oran-1837-death-pilot/layout/kraken-spread-split/pages.jsonl
```

This route avoids the midpoint crop. Long line centers anchor two text-column groups; marginal notes and other short lines are assigned to the closer column. Each group gets a 120-pixel padded content frame. This is line grouping, not physical gutter detection. Padding can overlap the facing page, and lines missed by Kraken still require visual checking. The large region polygons alone are unsuitable because Kraken merges both pages on two of our four scans.

Review `layout/kraken-spread-split/overview.jpg` for assignments and frames; `crops.jpg` shows the actual eight crops. These use separate page IDs and preserve the baseline inputs. Replace `churro8` with `teklia` or `teklia8` to test those models on the same manifest.

### 5. Kraken lines → TrOCR French / PyLaia Belfort

After the full-scan Kraken/grouping steps above:

```bash
"$CPU_PY" line_pilot.py prepare
"$CPU_PY" recognize_lines.py --model trocr
"$CPU_PY" recognize_lines.py --model pylaia
"$CPU_PY" line_pilot.py report
```

This is a fixed **30-line pilot**, not an all-register line pipeline: all 29 detected lines on the first handwritten page plus the Joseph Abraham line on the last page. Kraken rectifies the polygons along their baselines; the shared crops have white outside-polygon fill and a four-pixel border. Each recognizer then applies its own required normalization. PyLaia uses a validated minimal inference adapter with greedy CTC decoding and no external language model.

Open `data/registers/oran-1837-death-pilot/line-pilot/comparison.html` to review each line image and both readings. Raw results are `trocr.jsonl` and `pylaia.jsonl`; `comparison.txt` is the text version. Detector order is not verified act reading order. [Detailed findings and adapter validation](docs/line-pilot.md).

### 6. Original full-scan recognition

```bash
"$OCR_PY" transcribe.py --model churro8 --whole-scans --limit 1
```

This bypasses all page crops and keeps the input as the original two-page JPEG. It is an explicit experiment; our earlier full-scan tests were poorer than single-page recognition.

## Streaming full Oran 1837 deaths register

**ANOM service incident:** see the [acquisition safeguards, offline resume commands and audit findings](docs/acquisition-incident.md). Use `--local-only` during the outage. `register-health.json` is the acquisition/completeness assessment; old output checkpoints alone do not certify scans.

This is an explicit full-register job, separate from the four-scan pilot:

```bash
caffeinate -i "$OCR_PY" full_register.py --model churro
```

Here `churro` means CHURRO **3B with 4-bit weights**. The command creates `config-full-oran-1837-deaths.yaml`, pins the source revision, and uses the baseline overlapping midpoint crops. It does not run every model or overwrite the pilot.

The first phase resolves every matching catalogue entry and all manifest canvases, including continuations, then deduplicates scan URLs. This phase caches **metadata only**, with five-second request spacing. It does not pre-download the register's images or guess scan filenames. Current catalogue coverage is not independent proof that no physical or unindexed pages are missing.

Catalogue pagination uses 20 entries per request: ANOM requires a page size strictly below 100. The corrected request was validated live across all 11 pages / 217 distinct Oran 1837 deaths entries. Caches include page size in their names to prevent mixing pagination offsets; the validation receipt is `catalogue-pagination-validation.json` in the full-register folder. This validates catalogue traversal, not the complete transcription run.

Image processing handles **one original scan at a time**: validate acquisition → split → validate inputs → transcribe → verify saved JSON/TXT → atomically checkpoint → continue. **During the ANOM incident, scans and crops are retained; automatic cleanup is disabled.** The cached model weights, raw text, source URLs, checksums, coordinates, catalogue links and progress records are retained. Original pilot images are untouched. A separate MLX worker handles each scan, releasing its model memory before the next worker.

**Resume with exactly the same command.** Completed scan checkpoints verify their output checksums and skip both download and inference. An interrupted scan keeps its images; any completed first page is reused by the transcription worker. Changed or incomplete checkpoint artifacts are preserved under `checkpoints/invalidated/` before retry. A lock prevents concurrent full-register runs from sharing temporary images. Source validation is assessed separately from output checkpoint checksums. Already completed scans are not re-downloaded merely because `--keep-images` is added later.

Outputs are under `data/registers/oran-1837-deaths-full/`:

- `discovery-progress.json`: metadata discovery progress.
- `progress.json` and `checkpoints/`: scan completion and verified artifact checksums.
- `transcriptions/churro/`: independent raw XML JSON/TXT readings.
- `review.txt`: accumulating review packet; text remains unverified even if checkpointed.
- `pages.jsonl`, `acquired.jsonl`: geometry/acquisition provenance; local image paths may have been cleaned. Use source URLs and crop coordinates for later image retrieval/review.

To rebuild only the review packet, run `"$OCR_PY" full_register.py --stage review`. The standalone `run.py pilot` remains capped at the pilot subset and must not be used to acquire this full-register configuration.

## Results, review and benchmarking

Baseline review:

```bash
"$OCR_PY" run.py review
```

This writes `review.txt` and `review-pages.json` for the default page manifest plus any full-scan manifest. It includes retained historical model readings even when their weights have been removed. **It does not automatically include experimental crop manifests or line outputs.**

Existing experiment packets:

- `layout/kraken-framed/comparison.html`: baseline versus framing of midpoint pages.
- `layout/kraken-spread-split/ocr-comparison.html`: baseline, midpoint framing and full-scan grouping.
- `layout/kraken-spread-split/churro8-latest.txt`: latest grouped-page CHURRO reading.
- `line-pilot/comparison.html`: both line recognizers and their source images.

These paths are under `data/registers/oran-1837-death-pilot/`. The page comparison packets are saved snapshots of the measured runs; `run.py review` does not regenerate them. The line report can be regenerated with `line_pilot.py report`.

Model output lives under `transcriptions/{model}/{page_id}-{run_id}.json` and `.txt`. MLX results retain input checksums, model revision, prompt, settings, software versions, timing, memory and raw text. Different input crops get separate readings. CHURRO generates XML directly; its descriptions, dates and structure are model guesses, not verified archival metadata.

Review names, dates, margins, signatures, relationships, omissions and continuation against source images. A completed run or agreement between models does not establish correctness. For a manually corrected reference:

```bash
"$OCR_PY" benchmark.py path/to/raw-model-output.json path/to/verified-reference.json
```

The reference accepts `text` and optional `names`, `dates`, `relationships` arrays. Metrics include character error rate and exact-string recall for supplied evidence; no reference means no accuracy score.

## Municipal catalogue-link inventories

`catalogue.py` builds a metadata-only inventory of populated **year × record-type** searches in ANOM's Oran civil-register catalogue. It reads the search form's published configuration and its public search endpoint, observes five-second request spacing, caches responses, and resumes from cached queries. It does not download scans or enumerate every act.

```bash
"$CPU_PY" catalogue.py
```

Outputs are in `data/catalogues/oran/`: `catalogue-links.html` for clickable browsing, `.jsonl` for processing, `.txt` for plain links, and `status.json` for coverage/completion and source information. Counts refer to catalogue entries, not unique scans, acts or physical registers. Multi-year entries can appear in several yearly searches. The scope is civil records for the city of Oran, not every ANOM collection mentioning the city or department. Resolving all scan paths would be a separate stage: traverse the result manifests and deduplicate image services, as our pilot already does.

The same collector supports **Tlemcen, Blida and Sidi Bel Abbès**, with separate output folders and caches. Open `data/catalogues/index.html` to browse the combined catalogue index. See [municipal catalogue inventories](docs/municipal-catalogues.md).

```bash
"$CPU_PY" catalogue.py --municipality TLEMCEN --municipality BLIDA --municipality 'SIDI BEL ABBES'
```

The completed 26 November 2026 snapshot contains **449 populated year/type links**, covering **79 populated years within 1837–1923** and **12 record types**. All 87 years in that range were checked. The per-query counts sum to the catalogue's 194,239 Oran entries. See [inventory provenance and scope](docs/oran-catalogue.md).

## Reviewed acts and search

The separately supplied 1849 index images have a [row-level export and review guide](docs/index-export.md): 455 unverified rows from 14 images, with uncertain normalized fields left null and source images retained.

For the completed 4-bit register readings, `"$CPU_PY" export_entries.py` builds a separate [entry-level draft JSON](docs/entry-export.md), with 143 filled drafts and 74 blank/ambiguous catalogue records in the initial export. It preserves ANOM addresses, page/scan references and exact OCR fragments. All texts remain unverified; this does not replace manually reviewed act publication below.

The same export folder also contains `register.md` and searchable `register.html`: entry drafts plus all 208 saved page readings in one human-readable file per format. Run `"$CPU_PY" export_entries.py --markdown-only` to refresh these reading copies from existing outputs.

Complete-act boundaries and grounded structured extraction are not automated yet. Define reviewed acts in `review-acts.json` using `examples/review-acts.json`, with ordered fragments referencing raw model outputs. Fragments use zero-based character offsets `[start:end]`. Dates need value, basis and supporting text; people and relationships need verbatim evidence. Keep `verification_status: unverified` until checked against the images.

```bash
"$OCR_PY" run.py publish --review-file data/registers/oran-1837-death-pilot/review-acts.json
"$OCR_PY" search.py 'El Kanoui' --fuzzy
```

Publication validates evidence and completeness, then creates acts/people JSONL, register text and SQLite FTS5 search. It preserves one person occurrence per mention rather than merging names. This path is tested with synthetic fixtures; no real historical people dataset has been published.

## Data, retention and tests

`config.yaml` controls the pilot, models and baseline geometry; paths resolve relative to the config file. `run.py` accepts `--config`. Data, model weights and virtual environments are ignored by Git. Source scans, all pilot readings, geometry receipts and comparison artifacts are retained.

Housekeeping removed OCRia weights, stale partial downloads, unused temporary Teklia resize images and Python caches. **CHURRO 4/8-bit, original CHURRO weights, Teklia 4/8-bit and source weights are retained**, along with Heron and both line recognizers. The cleanup receipt is `data/cleanup/2026-11-26/receipt.json`. The original acquisition setting still caps the pilot; nothing scales automatically to a whole register.

```bash
"$CPU_PY" -m unittest discover -s tests -v
```

Reports: [acquisition, historical snapshot](docs/pilot-acquisition.md), [initial failed recognizers](docs/pilot-transcription.md), [CHURRO trials](docs/churro-pilot.md), [OCRia trial](docs/ocria-trial.md), [single-page layout](docs/layout-pilot.md), [full-scan grouping and OCR](docs/full-scan-layout-pilot.md), [line recognition](docs/line-pilot.md). Earlier reports describe the state when written; the baseline and commands above describe the current workflow.
