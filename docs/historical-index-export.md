# Supplied Oran 1849 death-index images

The separate export in `data/indexes/oran-1849-deaths/entries.json` contains **455 rows from 14 user-supplied images**. This is a partial alphabetical index, not the complete 1849 register. It is separate from the 1837 act transcription export.

Each row preserves an act-number reading, name reading, indexed act date, source-image sequence and row number. Source references include a retained image, dimensions and SHA-256 checksum. No original ANOM addresses were supplied for these attachments, so `original_document_url` is null. Attachment sequence is not an archival page number. Dates describe acts as indexed, not asserted dates of death.

All readings are unverified visual drafts. Brackets and question marks identify uncertain readings; corresponding normalized fields are null. There are 112 rows with explicit uncertainty flags, including one impossible calendar-date reading preserved without correction. Other rows still need manual checking. Ditto months are expanded only within each image; unclear months remain unresolved until an explicit month appears. Repeated act numbers remain separate rows.

`review.html` places the rows alongside expandable original images for manual review. `readings.txt` holds the editable draft; rebuild JSON, JSONL, provenance and review files with:

```bash
../../work/.layout-venv/bin/python index_export.py
```
