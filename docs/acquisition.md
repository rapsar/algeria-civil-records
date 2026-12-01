# Acquisition and completion

The working default processes each scan as soon as its URL is found. Catalogue entry links and their manifests locate real image URLs; the pipeline does not enumerate guessed scan filenames. Shared images are deduplicated. Catalogue counts cannot be interpreted as distinct scans, acts or physical-register completeness.

Missing IIIF URLs return 404: save the URL/error, skip that resource for the process, and continue. A later manual resume may retry it. A legacy global hold caused solely by 404 is ignored without deleting the incident report. Other restrictions and error-image holds remain active. No automatic rapid retries occur.

**Known limitation carried over from the established pipeline:** the downloader currently asks for `info.json` before constructing its full-size JPEG request. A missing `info.json` causes that scan to be skipped; this does not prove the JPEG is unavailable. The 1846 snapshot's 315 skips are metadata-endpoint failures. A JPEG fallback needs separate implementation and validation; it has not been silently introduced during repository consolidation.

Images must pass HTTP, content, dimensions, duplicate and error-card checks. A syntactically valid JPEG can still be a server error image. Heuristics do not authenticate archival content. Failed/suspect inputs and incomplete work are retained for review; successfully checkpointed scan/crop bytes are deleted unless retention was requested. Do not interpret the preprocessing message “originals retained” as final retention: cleanup occurs after the OCR checkpoint is committed.

A source register is incomplete when expected scans/pages are missing or rejected. A pass can finish with skips. Matching output hashes establish file integrity, not correct transcription. Valid XML does not establish accurate names/dates/ages. Content-validation receipts are kept even when successful image bytes are removed; legacy images lacking sufficient receipts can remain unverifiable.

Checkpoints use the model recipe and preprocessing options. Imported checkpoints are mapped to explicit model names and hashes of the migrated output files. Interrupted scans retain inputs, and completed page files remain available for resume. Changed checkpoint artifacts are preserved under `checkpoints/invalidated` rather than silently discarded.
