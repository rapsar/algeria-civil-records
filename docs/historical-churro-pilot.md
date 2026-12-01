# CHURRO-3B trial

> Historical experiment snapshot. See [the README](../README.md) for the current baseline, retained models and runnable routes.

Added 25 November 2026. Use the official `stanford-oval/churro-3B` checkpoint with the installed MLX-VLM Qwen2.5-VL implementation. The original Hugging Face safetensors are downloaded and converted locally to 4-bit MLX weights; the Qwen2.5-VL adapter includes upstream-to-MLX weight-name mapping. No third-party quantization or custom remote Python code is required. Actual checkpoint loading and output quality remain unverified until the Terminal trial succeeds.

The [upstream CHURRO template](https://github.com/stanford-oval/Churro/blob/main/src/churro_ocr/templates/presets.py) uses a system instruction requesting XML and an image-only user message. This trial follows that template, preserving the XML as raw output. It does not reuse the earlier French Qwen prompt. Pixel limits match the official checkpoint's [preprocessor configuration](https://huggingface.co/stanford-oval/churro-3B/blob/main/preprocessor_config.json). The output limit is 8,192 tokens; truncation and repetition remain visible review warnings. This is an experimental MLX execution path, not the authors' PyTorch backend.

The [official weights](https://huggingface.co/stanford-oval/churro-3B/tree/main) total approximately 7.5 GB, plus inference memory. They use the Qwen research license, separately from this project's MIT code. The Mac has 16 GB or less unified memory, so the trial uses local 4-bit quantization. This may affect accuracy relative to original BF16 weights. Conversion and inference memory use have not been measured. If conversion or loading runs out of memory, capture the error.

From the project directory, run one handwritten page first (the right page of scan 0604):

```sh
../../work/.venv/bin/python transcribe.py --model churro --page-id 3c22877b6db53eb3381470c7
```

Then regenerate and open the comparison:

```sh
../../work/.venv/bin/python run.py review
open data/registers/oran-1837-death-pilot/review.txt
```

CHURRO's independent JSON and TXT files appear under `data/registers/oran-1837-death-pilot/transcriptions/churro/`. Model revision, prompt, preprocessing limits and output format are recorded. Previous readings remain unchanged. If the first page looks promising, use `../../work/.venv/bin/python run.py transcribe --model churro` to process all eight pages, followed by the review command.

The agent's attempted local trial still fails at `import mlx.core` with “No Metal device available.” This happens before weight downloading, so the GPU-accessible Terminal session is required.
