# Entry-level draft export

`export_entries.py` assembles the completed CHURRO 4-bit page readings into review JSON. It does not publish verified acts or extract genealogy entities.

The first export has 217 rows, one per ANOM catalogue ARK: 143 assembled draft texts and 74 blank texts. Some catalogue rows are duplicate references to the same inferred act; three have no catalogue name. These are preserved rather than silently merged, so 217 is not a claim of 217 distinct civil acts.

Outputs: `data/registers/oran-1837-deaths-full/entry-exports/churro/entries.json` (JSON array), `entries.jsonl`, `summary.json`, and `segmentation-candidates.json` (diagnostic candidates, not accepted entry text).

Human reading copies are `register.md` and `register.html` in the same directory. Both contain the 217 catalogue entry sections (143 drafts and 74 explicitly blank), followed by **all 208 saved page readings** in scan order. The page appendix includes material not safely assigned to an entry, so blank entries do not suppress the underlying readings. Page text reflows manuscript lines into paragraphs, labels marginal notes, omits model-generated XML metadata, and flags malformed or truncated output. No transcription wording is corrected. Source links, internal page links and the acquisition-audit caveat are retained. The standalone HTML has inline styling, text search, entry/page filters and a print layout; it loads no remote resources automatically.

Rebuild only the reading copies from existing JSON and page OCR without rerunning segmentation or inference:

```bash
../../work/.layout-venv/bin/python export_entries.py --markdown-only
```

The standard export also refreshes both reading copies. HTML rendering uses Python-Markdown, declared in `requirements.txt`.

Collapsed entry headings show the catalogue name and an unverified act date extracted from the entry's opening text. The display parser requires an explicit, valid 1837 date; it does not fill a missing year from the register metadata or substitute a later death date. Currently 98 entries have a supported opening date; others show `date non déterminée`. Entry text and JSON are unchanged by this display extraction.

Each row includes the catalogue name/metadata, ANOM viewer and manifest URLs, catalogue canvases, and possible left/right pages on those canvases. Filled drafts also include actual contributing scan filenames, page IDs, sides, image URLs, original checksums and crop coordinates. Ordered fragments record exact text, zero-based body-line ranges, raw OCR JSON paths and checksums. The body-line index excludes marginal notes, counts headings, and omits heading/empty lines when reconstructing the fragment text. Marginal readings are retained separately only when aligned to the catalogue name. No model-generated description or XML date attribute is promoted to authoritative metadata. Raw spelling and errors are preserved.

The method proposes starts from civic date-opening lines, follows physical scan/page order, skips film-leader images linked only to unnamed catalogue records, and aligns candidates to names within locally linked scans. This allows continuation beyond a catalogue manifest that lists only an act's starting image. Catalogue-linked page candidates are distinct from pages actually contributing accepted draft text.

Blank text is `""`. Reasons include malformed/token-limited pages, uncertain name matches, ambiguous competing candidates, likely merged neighboring acts, duplicated body lines, missing closure and unnamed catalogue records. Metadata and source links remain available for blank records. These criteria do not catch every recognition or boundary error; every filled draft remains `verification_status: unverified` and `assembly_status: draft`.

Validation reconstructed every filled text from its exact source fragments and checked source hashes. Tests cover cross-page continuation, a signature staying with its preceding act when a marginal note intervenes, malformed-page propagation, exclusion of XML metadata and quoted date lines, and accent-tolerant name matching. The full suite has 35 passing tests.

Reproduce with:

```bash
../../work/.layout-venv/bin/python export_entries.py
```

The default is the separate full-register config and `--model churro` (4-bit). Do not mix this draft export with `acts.jsonl` or verified publication. An 8-bit export can be made separately after that run completes, using `--model churro8`.
