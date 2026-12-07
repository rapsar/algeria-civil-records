# OCRia-1 one-page trial

> Historical experiment snapshot. See [the README](../README.md) for the current baseline, retained models and runnable routes.

Configured 25 November 2026; no inference results yet. The official `llamaindex/OCRia-1` checkpoint is Qwen3.5 based, an architecture present in installed MLX-VLM 0.8.1. This MLX conversion path remains experimental until executed successfully from Terminal.

Use `transcribe.py --model ocria --page-id 3c22877b6db53eb3381470c7`. It downloads the pinned source revision, converts to a separate 4-bit checkpoint, loads `prompt.txt` verbatim as the system message, supplies an image-only user turn and explicitly disables thinking. Greedy decoding and a 24,576-token limit follow the [official model card](https://huggingface.co/llamaindex/OCRia-1). No grounding, layout detector, custom remote Python or paid API is used. Outputs are saved independently under `transcriptions/ocria/` and included by `run.py review`.

Conversion explicitly retains BF16 for nonquantized tensors: the downloaded configuration declares float32 despite the published BF16 weights. The conversion dtype and thinking setting are recorded in output provenance. Pixel settings remain the checkpoint's defaults; they are not identical to CHURRO's preprocessing.

The checkpoint's weights are about 10.35 GB. A conservative initial check requires 18 GiB free for the source download, converted output and headroom. The attempted run stopped before downloading weights because only about 3 GiB was free. Cached model weights or transcriptions have not been deleted. Re-run from Terminal after freeing disk space. Model loading, conversion, memory use and handwriting accuracy are unverified.

The model has its own OCRia-1 Model and Code License, permitting evaluation but imposing restrictions on some production and commercial uses. This project's MIT license does not relicense those weights or optional upstream code. Recognition alone needs no upstream Python execution.

Nineteen project tests pass, including official-prompt loading, explicit thinking disablement and the pre-download disk-space guard. These tests do not verify GPU inference quality.
