# First transcription pilot — 25 November 2026

> Historical experiment snapshot. See [the README](../README.md) for the current baseline, retained models and runnable routes.

Both models completed all eight page crops when run from Terminal. The previous Metal-access blocker applies to sandbox execution; the user's Terminal run successfully performed inference.

| Model | Pages | Inference time, excluding model loading/download | Token-limited outputs | Peak MLX memory |
|---|---:|---:|---:|---:|
| lightonocr | 8 | 256.4 seconds | 7/8 | 6.60 GB |
| qwen | 8 | 866.6 seconds | 5/8 | 5.40 GB |

These are execution measurements, not evidence of recognition accuracy. Seven pages contain handwriting; the remaining page is a printed title card. All seven handwritten LightOnOCR outputs reached the 4,096-token cap. Five Qwen outputs did so. Inspection shows substantial repeated or implausible text. Even short Qwen outputs contain readings that require close verification. Neither model's outputs should be published as a genealogical dataset.

The comparison step used character alignment with the frequent-character heuristic disabled. That makes long repetitive readings expensive to compare. The heuristic is now enabled, and the review packet regenerated successfully. Token-limit and repeated-eight-word-sequence warnings are included. These warnings are screening signals, not calibrated accuracy scores. Raw model outputs are unchanged.

Review `data/registers/oran-1837-death-pilot/review.txt` alongside its linked original and crop paths. Begin with the title card and the first right-hand page, comparing both model readings against the image. No historical people or civil acts have been published.

Recommended next experiment after manual inspection: a small crop around one complete handwritten act, preserving its margin and act number. Compare both models on that same crop and a manually checked reference. Do not increase the token budget or rerun the entire register on the strength of these results. Repetition may reflect input scaling, model suitability or decoding behavior; the cause has not been established. Act-crop experiments and inference parameter changes need separate recorded runs.

Nine tests now pass. Actual HTR accuracy, CER, name/date accuracy and relationship accuracy remain unmeasured until manually verified reference text exists.
