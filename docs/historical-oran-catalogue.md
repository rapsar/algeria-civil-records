# Oran civil-register catalogue inventory

Completed 26 November 2026. Scope: ALGERIE / ORAN in ANOM's public civil-register catalogue, grouped by populated year and record type. This does not cover every ANOM collection mentioning Oran, the whole department, all physical registers, or individual scan URLs.

## Coverage

- 449 populated year/type links.
- 12 record types: births, deaths, marriages, divorces and the annual/decennial table categories returned by ANOM.
- Populated date bounds: 1837–1923, established through the public range query.
- Every year in that inclusive range checked: 87 years; 79 populated, 8 empty.
- 194,239 indexed catalogue entries reported for Oran. Year/type counts sum to that same total in this snapshot.
- The public form's complete date range also returned that same total, so no additional Oran entries were reported outside the inventoried date bounds.

The search endpoint caps its ordinary total at `10000, relation=gte`; the collector uses the exact ORAN municipality facet count for the whole-catalogue count. It checks that record-type buckets cover each year's total, requesting the complete type facet where needed. Counts are not unique scan or person counts.

## Files

Under `data/catalogues/oran/`:

- `catalogue-links.html`: human-readable table with an ANOM link for each populated year/type.
- `catalogue-links.jsonl`: one machine-readable record per link, with year, type, entry count, territory and commune.
- `catalogue-links.txt`: plain links grouped by year/type.
- `status.json`: completion, coverage and export/source details.
- `cache/`: public form/configuration and raw API responses used to establish coverage and counts.
- `link-validation.json`: a direct API check of the exported 1837 deaths filter.

Each link applies the published form's territory, commune, exact type facet and single-year range parameters. This is a search link, not a claim that one physical register corresponds to each row. A live check of the 1837 deaths link returned 217 entries, matching the pilot's observed catalogue count. All exported links were also checked for matching query filters and unique year/type keys.

## Method and resumption

`catalogue.py` reads `window.searchConf` from the [official public form](https://recherche-bases-anom.culture.gouv.fr/rediffusion/search/search/form:etatcivilanom?page=1&size=20). That configuration identifies the public search endpoint and index. It uses the form's normal query parameters, five-second request spacing, verified TLS and local response caching. It stops on access restrictions. One transient connection reset near the end was recovered by rerunning from the cache. No images or full per-act index were downloaded.

Run `../../work/.layout-venv/bin/python catalogue.py` from the project folder to resume/rebuild from cached responses. This is a dated snapshot; a deliberate fresh catalogue refresh would require a separate cache or removing only this catalogue cache first.

## Later scan-path inventory

These catalogue links support automated discovery: enumerate each filtered result set, follow the published IIIF manifests, collect every canvas image service including continuations, then deduplicate by image-service URL. The pilot's `discover.py` demonstrates this on observed 1837 deaths manifests. The complete collection-level traversal is not implemented by this inventory command. Do not extrapolate scan sequences from filenames or equate the 194,239 entries with images.
