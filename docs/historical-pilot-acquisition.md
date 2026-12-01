# Acquisition pilot — algeria-archive

> Historical experiment snapshot. See [the README](../README.md) for the current baseline, retained models and runnable routes.

Checked 25 November 2026. **Automated acquisition succeeded.** Four distinct, full-resolution ANOM scans were downloaded without authentication, guessed image enumeration, Geneanet automation, or disabled TLS checks. **Local model transcription is blocked by Metal GPU access in this sandbox.** No OCR text, people, CER, inference speed or memory results exist yet.

## Interface and identification

The [official first-research page](https://archives-nationales-outre-mer.culture.gouv.fr/faire-une-recherche/faire-sa-premiere-recherche) now links to the new Ligeo-based [civil-register catalogue](https://recherche-bases-anom.culture.gouv.fr/rediffusion/search/search/form:etatcivilanom?page=1&size=20). The legacy URL timed out in the research tool. The new interface initially loaded slowly but became functional. Older search snippets mentioning maintenance are insufficient evidence of its present status.

Searching ALGERIE / ORAN / Décès / 1837 returned **217 catalogue entries**. These are catalogue entries, not a verified count of distinct civil acts. The handoff's 208 Geneanet indexed acts and 104 scans remain unverified collection-level figures. The first downloaded scan visibly has an Oran / 1837 / deaths / acts **1–209** title card. These different counts must be reconciled before declaring a complete register.

The [EL KANOUI, MORDKAI act viewer](https://recherche-bases-anom.culture.gouv.fr/rediffusion/search/view/ark:/61561/da340aff8d242501f36fb952a5ed2fb7) publishes a Presentation 2 [IIIF manifest](https://recherche-bases-anom.culture.gouv.fr/rediffusion/search/manifest/ark--61561-da340aff8d242501f36fb952a5ed2fb7/manifest). The viewer HTML explicitly supplies this manifest URL. Resources expose IIIF image services. Although the manifest describes Image API 2, `info.json` reports Image API 3, so the downloader requests `/full/max/0/default.jpg`.

Verified identifiers include act ARKs and image identifiers under film **00S230**, files `DAFANCAOM02_ALGEC00S230_0604.jpg` through `0607.jpg`. **00S230 is an image-path/film identifier; the register-level archival cote has not been established.** It is kept null rather than invented. An act manifest can contain multiple continuation canvases: the PICONE, ANTONIO manifest supplied both 0605 and 0606. Discovery deduplicates images by service URL. ANOM metadata is provenance, not independently verified OCR ground truth.

## Files and quality

| ANOM image identifier | Dimensions | Bytes | SHA-256 |
|---|---:|---:|---|
| DAFANCAOM02_ALGEC00S230_0604.jpg | 4317 × 3168 | 545,508 | `01d8dd376c67aae134b51150ec76517992ce6af398bb959fef9a5fe3f4673f36` |
| DAFANCAOM02_ALGEC00S230_0605.jpg | 4301 × 3168 | 629,382 | `9428f45fefdb7c429bcf808b40c56b931c3082b1b833ba5658ae57d2af7a8890` |
| DAFANCAOM02_ALGEC00S230_0606.jpg | 4310 × 3168 | 644,803 | `e4802dc5a62211637e763c65109dcd31741fe36b35cbc00f397e91b8c55bf1f6` |
| DAFANCAOM02_ALGEC00S230_0607.jpg | 4308 × 3168 | 639,583 | `e2d77bcc20b5495c48b183a0554778e877dd36e8dd637e874fc409bcdec6f90b` |

Total original JPEG storage: **2,459,276 bytes (2.35 MiB)**. All four pass Pillow verification and full pixel decoding. Eight overlapping page crops were generated as lossless PNGs, with original checksums, EXIF orientation and crop coordinates retained. Originals remain untouched.

![Four acquired ANOM scans](pilot-contact-sheet.jpg)

Visual inspection confirms handwritten double-page scans, margin names, faint ink, a title card and acts crossing page boundaries. The first scan includes the beginning of act 2 at the bottom, which continues on a later page. Source resolution is plausible for an HTR trial; practical recognition accuracy is **unmeasured**. These four consecutive early scans are an acquisition sample, not a representative benchmark across years and styles. The title-card page should be checked for hallucinated transcription.

Full original/source URLs, dimensions, bytes, manifest/canvas IDs and checksums are in `data/registers/oran-1837-death-pilot/acquired.jsonl`. Cached manifests and `info.json` documents accompany them.

## Caching, interruption and scaling

A second acquisition run verified the SHA-256 of each existing scan and reused **4/4** without downloading them again. A live interruption test saved a 65,536-byte prefix, recorded the server ETag, then sent `Range` with `If-Range`. **This ANOM endpoint ignored byte ranges and returned HTTP 200.** The downloader safely restarted instead of appending a second full JPEG. The resulting SHA-256 matches the original. Live evidence is in `live-resume-check.json`.

True HTTP 206 continuation and ignored-range restart are both tested with controlled responses, alongside bad Content-Range, checksum tampering, invalid HTML/image payloads, HTTP 401/403/429 and redirects. Thus acquisition resumes at image boundaries on the live service; efficient byte-level resume is not established there.

Using the handoff's provisional 104 scans, the observed mean JPEG size implies approximately **61.0 MiB** of original images. At the site's five-second delay, 104 image-only requests require at least about 8.7 minutes of spacing, plus transfer time. If each scan also requires manifest and image-metadata requests, three requests per scan imply about 26 minutes of spacing. These are arithmetic planning estimates, not measured whole-register throughput. Page PNGs, model weights and intermediate files require additional storage. Register membership/counts must be discovered rather than extrapolated from consecutive filenames.

## Access and bulk-use limits

The [public robots policy](https://recherche-bases-anom.culture.gouv.fr/robots.txt) requests a five-second crawl delay and does not exclude the manifest or image routes used here. The client enforces at least that spacing, verifies TLS, restricts source hosts, checks robots and stops on authentication failure, access denial, redirects or rate limiting. No security mechanism was bypassed.

ANOM's [reuse policy](https://archives-nationales-outre-mer.culture.gouv.fr/faire-une-recherche/la-reutilisation-des-archives) permits reuse of eligible public information subject to provenance, integrity and applicable rights restrictions. Reuse permission is **not a documented bulk-download service guarantee**. No published bulk API contract, unlimited scraping permission or downloadable register ZIP was established in this investigation. The public viewer's own IIIF interface supports this limited pilot; full-register and collection-scale acquisition need confirmation of acceptable use and service capacity. No Geneanet images or indexes were downloaded automatically.

## Transcription blocker and next action

Apple Silicon arm64 and Python 3.13 were detected. Base dependencies and `mlx-vlm 0.8.1` installed in the workspace environment. Importing `mlx.core` fails with **No Metal device available** before model weights are downloaded. Sandbox execution cannot benchmark either MLX model. Run the documented transcription command in a normal Terminal session with Metal access, then regenerate `review.txt` for manual inspection.

LightOnOCR uses the model card's empty OCR prompt; Qwen uses the French verbatim-transcription prompt. Each runs in a separate process and stores independent readings. Model references: [LightOnOCR MLX card](https://huggingface.co/mlx-community/LightOnOCR-2-1B-4bit), [Qwen MLX card](https://huggingface.co/mlx-community/Qwen3-VL-4B-Instruct-4bit), [MLX-VLM upstream](https://github.com/Blaizzy/mlx-vlm). [CHURRO](https://huggingface.co/stanford-oval/churro-3B) is optional: Qwen2.5-VL architecture makes conversion an investigation path, not verified MLX compatibility; its license is listed as qwen-research. No conversion or speed claim is made.

Recommended strategy: retain this four-scan cache, unblock local inference, review both model readings and complete-act boundaries manually, supply verified reference text for benchmarks, then decide whether to expand. Act-crop experiments, automated structured extraction, full-register completeness validation and streaming cleanup remain later milestones. The test suite verifies reviewed-act publication and search using synthetic fixtures; it does not validate historical accuracy.
