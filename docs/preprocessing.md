# Preprocessing and recognition routes

| Route | Behavior | Recognition / status |
| --- | --- | --- |
| Simple split | EXIF correction, midpoint split, 80 pixels across the midpoint on each side (160-pixel overlap); full-resolution crops | Default: CHURRO 8-bit |
| Full scan | Original two-page spread passed directly | CHURRO/Teklia comparison; earlier tests less reliable |
| Heron | Detect layout blocks on full scans or existing pages | Layout comparison, no automatic crop-to-OCR route |
| Kraken framing | Union of detected lines/regions with generous padding | Optional page framing; mixed OCR gains |
| Kraken spread grouping | Group full-spread line detections into left/right content regions | Optional alternative to midpoint split; mixed gains |
| By-line | Kraken polygons/baselines rectified into individual lines | Experimental French TrOCR and PyLaia Belfort pilot |

Default geometry is configured in each register YAML. It is reversible from saved crop coordinates; it is not learned physical-gutter detection. An act can span pages and a page can contain several acts.

The established experiment modules are preserved, now as package modules. Install the optional CPU layout dependencies separately before running them. Replace the configuration below as needed:

```bash
python -m algeria_civil_records.layout --config configs/registers/oran-1837-deaths.yaml --detector kraken --whole-scans
python -m algeria_civil_records.split_spreads --config configs/registers/oran-1837-deaths.yaml --padding 120
python -m algeria_civil_records.layout --config configs/registers/oran-1837-deaths.yaml --detector heron
```

These routes require locally retained images. Historical notes with the `historical-` prefix describe the earlier experiments and old commands; they are not the current CLI reference. Line-pilot selection remains an experiment with fixed page/line choices and is not an unattended bulk-processing route.
