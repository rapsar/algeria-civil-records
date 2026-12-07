# ANOM IIIF acquisition incident, 27 November 2026

A single request to the user-supplied `00S221/..._0637.jpg/full/2000,/0/default.jpg` endpoint returned HTTP 404 with a valid **256 × 256 PNG** containing “can't create” and a server filesystem path. The exact response bytes, URL, headers and timestamp are retained under `data/service-incidents/2026-11-27/`. Other endpoints may return HTTP 200 error cards; HTTP status and successful image decoding are insufficient.

## Protection and retention

`download.py` validates new downloads and cached originals before accepting them. `image_quality.py` checks image decoding, minimum dimensions, expected manifest dimensions (5% tolerance), sparse/error-card layout, and repeated encoded or decoded images across different source URLs. Exact normalized thumbnails also detect identical rendered content. Optional installed Tesseract adds an error-text check. Its absence is explicitly reported; geometric checks still reject the observed card and sparse full-resolution cards. These checks are conservative heuristics, not proof of archival authenticity. Genuine blank pages or unusually sparse scans can require manual review.

`preprocess.py` checks originals again; `transcribe.py` checks page inputs before cache reuse or inference. Transcription review and audit flag server-error phrases. Suspect downloads are not promoted to valid scans. Their bytes and validation reports are preserved under `.part.rejected-*`; existing scans and transcriptions are preserved. During this incident, the full-register runner retains successful scans and crops as well: automatic image cleanup is disabled, so subsequent network-enabled work will consume additional disk space.

The first IIIF HTTP/access/network failure or rejected image opens a persistent **24-hour circuit breaker** in `data/acquisition-health.json`. There is no automatic retry loop. Blocked requests do not extend the original cooldown. Failure evidence in `data/acquisition-failures/` records source URL, error/status, time, validation results and retry time. After the cooldown, at most the next attempted request probes the service; another failure opens the circuit again. An independently confirmed recovery permits explicit `--resume-network`. Catalogue requests are not service-recovery probes. The separately scheduled daily service check is unchanged.

Already running Python processes retain old code. Stop the old Terminal job with Ctrl+C before resuming with these protections.

## Offline resume and audit

From the repository directory:

```bash
../../work/.layout-venv/bin/python audit_images.py
../../work/.venv/bin/python full_register.py --model churro8 --local-only
```

Local-only mode sends no network requests through the acquisition client. It skips missing scans, processes later retained validated scans, and reuses intact output checkpoints. Cached model weights must already be available for MLX inference. If missing or unverifiable inputs remain, the command exits nonzero and reports the register as incomplete; this does not discard successfully processed pages. All retained images are kept.

After the daily check has independently confirmed recovery, resume with:

```bash
../../work/.venv/bin/python full_register.py --model churro8 --resume-network
```

The audit itself never downloads or deletes. Every registered dataset gets `acquisition-audit.json` (per-scan URLs and evidence) and `register-health.json` (summary and per-model coverage), with timestamped combined snapshots in `data/audits/`. Completion requires discovery count agreement, full expected page coverage, valid acquisition evidence for every scan, and matching saved inputs. Missing/changed checkpoint artifacts and error-image text prevent successful completion. Streaming completion flags are updated from this assessment. Legacy `completed_unverified` checkpoints establish output persistence, not source-image validity.

## Initial audit findings and limits

The retained pilot's four originals pass the new checks, with no repeated scan content detected. The full-register metadata contains **104 scans / 208 prepared pages**, and the historical acquisition log has 104 distinct scan checksums with plausible dimensions matching the manifests. No saved transcription contained a recognized server-error phrase. CHURRO 4-bit has **208/208** page outputs. The CHURRO 8-bit job was still active and incomplete during inspection; counts in audit snapshots are time-specific.

Only five full-register source scans could be checked locally at the initial snapshot (including four retained pilot copies); **99 originals had already been removed by the previous streaming policy**. Hashes, dimensions and plausible OCR do not certify those missing bytes. The full runs therefore remain **incomplete for acquisition validation**, without asserting that these 99 scans are corrupt. There is no confirmed affected scan in these saved runs. Full source certification requires reacquiring the missing scans after recovery and comparing their hashes, or an equivalent trusted original copy. The outage sample is from `00S221`; this full-register run uses `00S230`, so the sample alone does not prove that this register was affected.

The audit reads live files atomically, but an old active worker can change the dataset during the audit. For a stable final snapshot, stop it and rerun the offline audit. Physical register completeness beyond the observed catalogue manifests is not established. Existing 1837 entry exports remain unverified drafts and are preserved.

## Reviewed blank microfilm frame

The left crop of scan 84 (`DAFANCAOM02_ALGEC00S231_0001.jpg`, page `cb2a2af8fc752deaf1a66087`) triggered the sparse-layout detector. Visual inspection of the crop and full original showed a black film frame with scratches and specks, without visible writing. This is a sparsity false positive, not the observed server error card.

`data/image-reviews.json` records checksum-specific non-text reviews for this original and both crops. A matching review can waive only the sparse-layout issue; small dimensions, mismatched dimensions, corrupted bytes and recognized server-error text still reject the image. Changed bytes require a new review. The worker saves explicit `transcription_status: reviewed_nontext`, `text: ""`, `inference_performed: false` results before loading model weights. Audit reports count these reviewed non-text pages separately. Existing OCR outputs and historical failure logs are preserved.

The stream accepts these skip receipts as accounted-for pages. A current worker's page-validation failure is checkpointed and collection continues to later scans; unresolved failures still prevent successful completion. Other worker failures, such as an inference crash, still stop the run rather than repeatedly attempting a failing model.
