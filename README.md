# algeria-civil-records

Transcription and review of Algerian civil records from the 1830s to the 1950s. The default recognizer is **CHURRO 3B with 8-bit weights**, named `churro-8bit`.

The existing Oran marriage datasets for [1863](data/oran/marriages/1863/) and [1865](data/oran/marriages/1865/) are under `data/`. The newer pipeline outputs are under `records/`.

**All model readings and assembled entry drafts are unverified.** Names, dates, ages and even event wording can be wrong in otherwise readable output. A completed pass does not imply complete register coverage or verified historical facts.

## Install

Python 3.10 or later is required. Run MLX inference from a Terminal on a compatible Apple Silicon Mac.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[mlx]'
```

For reviewing/exporting saved results without inference, install with `python -m pip install -e .`. Optional layout and line-recognition experiments use `.[layout]` in a separate environment; see [preprocessing routes](docs/preprocessing.md).

Run commands from this checkout. The checkout holds configuration, catalogues and durable records; `workspace/` holds disposable files. Repository paths in saved JSON are relative and resolve against the current checkout, so moving it does not require the previous owner's home directory. `ALGERIA_CIVIL_RECORDS_HOME` can select another data/configuration root when using the installed package elsewhere.

## Transcribe one register

```bash
algeria-civil-records transcribe --register oran-1847-deaths --model churro-8bit
```

Equivalent selection:

```bash
algeria-civil-records transcribe --commune oran --year 1847 --type death --model churro-8bit
```

The command looks up an entry link, processes each newly encountered scan immediately, and then looks up the next link. It does not wait for a full inventory of scan links. A scan is downloaded, validated, split into overlapping single pages, transcribed, and checkpointed. Successful scans and crops are removed by default. Existing valid checkpoints are skipped; repeat the same command to resume. Add `--keep-images` when source-image inspection is needed, or `--local-only` to forbid network access.

A 404 is logged and skipped for that individual URL, without blocking other scans or registers. Requests remain spaced at least five seconds apart, with no automatic retries. Access restrictions, rate limits and detected server error images retain their protective holds. Validation checks dimensions, error-card layouts, checksums and unexpected repeated images. See [acquisition behavior and limitations](docs/acquisition.md).

Available configurations: `oran-1837-deaths`, `oran-1837-births`, `oran-1846-deaths`, `oran-1847-deaths`. Add another YAML under `configs/registers/`, using those files as examples. The known catalogue count is an indexed-entry count, not a scan count. Catalogues for Oran, Tlemcen, Blida and Sidi Bel Abbès are under `catalogues/`.

## Models

| Name | Precision |
| --- | --- |
| `churro-4bit` | CHURRO 3B, 4-bit quantization |
| `churro-8bit` | CHURRO 3B, 8-bit quantization; default |
| `churro-bf16` | Original CHURRO BF16 weights |
| `teklia-4bit` | Teklia Qwen2.5-VL-7B, 4-bit |
| `teklia-8bit` | Teklia Qwen2.5-VL-7B, 8-bit |

Pinned revisions and inference settings are in `configs/models.yaml`. Historical LightOnOCR, Qwen and OCRia readings/recipes are preserved for comparison; they are not default jobs. Old identifiers map explicitly in `configs/model-aliases.json`. CHURRO model size (3B) and weight quantization (8-bit) are separate properties.

Weights are not stored in Git. `HF_HOME` selects an existing Hugging Face cache. `ALGERIA_CIVIL_RECORDS_MODEL_CACHE` selects a local converted-weight cache; compatible conversions under old model directory names can be reused without changing them. Neither variable is required for a fresh installation.

## Read and export results

```bash
algeria-civil-records status --register oran-1846-deaths
algeria-civil-records audit --register oran-1846-deaths
algeria-civil-records review --register oran-1846-deaths
algeria-civil-records export --register oran-1846-deaths --model churro-8bit
```

Saved model text and provenance are under `records/<register-id>/transcriptions/<explicit-model-name>/`. CHURRO `.txt` files contain its original XML output; matching JSON includes text, source URLs, hashes, crop geometry and inference settings. CHURRO produces XML directly; the pipeline derives human-readable exports from it.

Exports appear under `records/<register-id>/entry-exports/<model>/` as entry JSON, Markdown and self-contained HTML with collapsed entries headed by name and an explicitly readable act date. The exporter marks missing scans and leaves entry drafts blank when they cross a gap. An interrupted run can export saved page readings and assemble drafts from the available catalogue links. Entry matching and dates remain unverified. Multiple experimental readings for the same crop require selecting a run before exporting.

Original model output is preserved separately from human-reviewed entry annotations. Previously assembled 1837 drafts and cautions are stored under `entry-drafts/`; generated reading copies can be rebuilt and are excluded from Git by default.

## Repository contents

```text
src/algeria_civil_records/   shared pipeline, sources, validation, OCR and exports
configs/                    model presets and register configurations
catalogues/                 saved municipal catalogue links and search configuration
records/<register-id>/      preliminary readings, metadata, checkpoints and failures
migration/                  import provenance and verification receipts
workspace/                  ignored downloads, crops, model caches and runtime files
tests/                      offline regression and incremental/resume tests
docs/                       current behavior plus labeled historical experiment notes
```

The migration is a read-only snapshot of earlier work. OCR text is unchanged; JSON path fields and model labels were normalized, and checkpoint artifact hashes were rebuilt for the imported files. [Snapshot details](migration/snapshot.json) record source activity and counts. Existing source folders and running jobs were not modified. Current run status can differ from the historical snapshot after new work resumes.

## Tests and publishing

```bash
python -m unittest discover -s tests -v
```

The tests exercise acquisition validation, missing resources, incremental ordering, cross-page entry handling, resume and cleanup without downloading weights or making network requests. Actual Metal inference must be checked on the target Mac; this consolidation does not claim a new handwriting accuracy benchmark.

See [publishing changes](docs/publishing.md).

Code retains the existing MIT license. Archival images and model weights retain their separate terms; preliminary transcriptions are labeled machine-generated and unverified.
