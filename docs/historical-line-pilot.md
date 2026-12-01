# Kraken lines: French recognizer pilot

Tested 30 identical line images with agomberto/trocr-large-handwritten-fr and Teklia/pylaia-belfort. The set comprises all 29 detected lines on the first handwritten page (0604 right), including marginal notes and signatures, plus the Joseph Abraham interpreter line on 0607 right. It is a targeted feasibility sample, not a representative accuracy benchmark.

## Extraction and recognition

`line_pilot.py prepare` uses Kraken's own `extract_polygons` with the full-scan polygons and baselines to rectify each line. Source images are inverted before extraction and the extracted patches inverted afterward, so Kraken's black outside-polygon mask becomes white. A four-pixel white border is added. Source pixels, coordinates, detector indices and checksums remain traceable in `line-pilot/lines.jsonl`; originals and existing page crops are untouched. Polygon errors can still clip characters or merge words from adjacent lines. The tiny isolated detector line 7 appears to be an artifact, not a reliable transcription target.

Both recognizers ran in float32 on CPU with four PyTorch threads, using the separate `.layout-venv` runtime (torch 2.8.0, transformers 4.57.6, Pillow 11.3.0, Kraken 6.0.3). No MLX environment packages were changed.

- TrOCR revision `43569d39eb8458ad55b1b0ccb1548e7ceb998aca`: checkpoint processor/tokenizer, deterministic four-beam decoding, maximum 128 new tokens. Model-specific processing converts the shared crop into its expected image tensor.
- PyLaia revision `d35f921605314afc7324310081bee55a805a0b9f`: grayscale, inverted, fixed height 128 preserving aspect ratio, greedy CTC without external language model. A minimal tensor inference adapter avoids installing the old training stack. It loads every parameter strictly from the published weights and matches the official PyLaia ConvBlock/LaiaCRNN/image_to_sequence evaluation path. Checkpoint loading uses `weights_only=True` with an explicit allowlist for primitive configuration values, PyTorch activation/RNN classes and inert training metadata references.

Adapter validation: logits matched the official PyLaia 1.1.2 wheel tensor path exactly on three pilot crops (maximum absolute difference 0.0), including a marginal name, body line and interpreter line. The reference was run in a separate process with package initialization bypassed and only the reviewed inference modules loaded; unused padded-batch/training modules were not run. Details and wheel checksum are in `pylaia-adapter-validation.json`. A control on three Belfort test images produced recognizable French, including `travail aux frais du traitement nécessaire.` versus reference `travail, aux frais du traitement nécessaire.`. Thus the poor Oran results are not evidence of a broken weight/architecture mapping. A small diagnostic on three pilot crops with inversion/contrast variants did not rescue recognition; those diagnostics are not the main 30-line run.

## Results

| Recognizer | Lines | Inference time, excluding loading/download | Empty readings | Token limit flags |
| --- | ---: | ---: | ---: | ---: |
| TrOCR French | 30 | 92.43 seconds | 0 | 0 |
| PyLaia Belfort, greedy | 30 | 0.92 seconds | 3 | 0 |

TrOCR reads substantial French text and gets `El Kanoui`, the opening date line and `Joseph Abraham`. It still changes personal names and occupations: the later body line renders the deceased as `Barloleine Galve`, and the interpreter line ends `qui nous à seron d'interprele`. It is useful as an independent reading to review; this pilot does not demonstrate superiority over page-level CHURRO. CHURRO's original unframed reading already included Joseph Abraham, while one later framed run omitted it.

PyLaia is mostly unusable on the tested Oran crops in this configuration: for example, the opening date line becomes `dan vil luitin le dooti111 1rn prl 3`, and the interpreter line becomes `2e  d 310116`. Its optional external Belfort language model has not been tested. Domain/handwriting/preprocessing mismatch remains possible; do not generalize this result to all PyLaia models.

No manually verified complete reference was created, so no CER/WER or accuracy percentage is claimed. Recommended next step: manually verify a small reference set before choosing any default recognizer. Retain CHURRO and TrOCR as separate readings for now.

## Artifacts and reproduction

Outputs are under `data/registers/oran-1837-death-pilot/line-pilot/`:

- `comparison.html`: each line image with both complete readings.
- `comparison.txt`: plain-text readings; `trocr.jsonl` and `pylaia.jsonl`: per-line outputs, timing and provenance.
- `sample-results.jpg`: three visual examples.
- `lines-01-10.jpg`, `lines-11-20.jpg`, `lines-21-30.jpg`: crop contact sheets.

From the project directory:

```sh
../../work/.layout-venv/bin/python line_pilot.py prepare
../../work/.layout-venv/bin/python recognize_lines.py --model trocr
../../work/.layout-venv/bin/python recognize_lines.py --model pylaia
../../work/.layout-venv/bin/python line_pilot.py report
```

Sources: [TrOCR model](https://huggingface.co/agomberto/trocr-large-handwritten-fr), [Belfort model](https://huggingface.co/Teklia/pylaia-belfort), [Belfort line dataset](https://huggingface.co/datasets/Teklia/Belfort-line), [official PyLaia inference documentation](https://doc.teklia.com/pylaia/usage/prediction/), [PyLaia source](https://github.com/jpuigcerver/PyLaia).
