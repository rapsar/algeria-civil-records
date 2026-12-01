# Municipal ANOM civil-register catalogue inventories

`catalogue.py` supports Oran (the default), Tlemcen, Blida and Sidi Bel Abbès. Each inventory lists populated **year × record-type catalogue searches**, with ANOM links and entry counts. It does not download scans or enumerate all individual acts.

```bash
../../work/.layout-venv/bin/python catalogue.py --municipality TLEMCEN --municipality BLIDA --municipality 'SIDI BEL ABBES'
```

Separate outputs are stored under `data/catalogues/tlemcen/`, `blida/`, `sidi-bel-abbes/`, and `oran/`. Each has `catalogue-links.html`, `catalogue-links.jsonl`, `catalogue-links.txt`, `status.json`, and cached query responses. Repeating the command resumes from those caches. No Oran data is replaced when another municipality is selected.

The collector uses the same published ANOM search configuration as the Oran inventory, with the municipality filter changed explicitly. The shared configuration's origin/checksum is recorded when copied from the existing Oran cache; query responses remain separate for each town. It establishes populated date bounds through range queries, checks every year between those bounds, and verifies that record-type facets account for the yearly count. Requests are spaced at least five seconds apart. Failures stop collection and preserve caches; reruns are manual, not automatic retry loops.

Counts refer to catalogue entries, not unique scans, people, acts or physical registers. A multi-year entry may contribute to multiple year searches. The inventory's completion means that all years within the observed populated bounds were checked for this public catalogue query. It does not establish that every town's original registers, every record type, or every ANOM collection has been indexed. Sparse or marriage-only results must not be read as proof that other archival records do not exist.

This is metadata collection through the catalogue API; it does not contact the IIIF image service. A complete catalogue inventory therefore does not establish image-service availability or the validity of any image. The existing IIIF incident hold and recovery checks remain separate.

For the original Oran snapshot and its provenance, see [Oran catalogue inventory](oran-catalogue.md). The current counts, checked years, dates and completion/error state for each new town are recorded in its `status.json`.

Multiword commune names require an exact facet in addition to the text query. For Sidi Bel Abbès, both collection requests and exported links include `facet[commune][0]=SIDI BEL ABBES`. The plain `query[commune]` parameter alone also matches other Sidi/Abbès communes. That broad query was rejected, and its cached response is retained as diagnostic evidence; it is not used in the completed inventory.

`data/catalogues/index.html` provides a combined entry point to the separate municipal catalogues. Each new town's `link-validation.json` records offline checks of every exported filter, year and count against the cached responses.

## Completed 27 November 2026 snapshot

| Municipality | Populated date bounds | Years checked | Year/type links | Indexed entries | Record types |
| --- | --- | ---: | ---: | ---: | ---: |
| Tlemcen | 1844–1921 | 78 | 79 | 4,026 | 2 |
| Blida | 1841–1923 | 83 | 257 | 40,266 | 6 |
| Sidi Bel Abbès | 1847–1923 | 77 | 231 | 59,891 | 6 |

All years in each inclusive range were checked and populated. All three public-form range queries covered the reported entries. All **567 exported links** were checked for exact municipality, record type and year filters; their counts match cached yearly facets. Each town has a `link-validation.json` receipt. The generalized collector and exact multiword-commune filter pass the 57-test project suite.

Tlemcen's returned types are `Mariage` and `Table annuelle des mariages`. Blida returns `Divorces`, `Décès`, `Mariage`, `Naissance`, `Sans vie` and `Tous actes`. Sidi Bel Abbès returns `Divorces`, `Décès`, `Mariage`, `Naissance`, `Table annuelle des naissances` and `Tous actes`. These are the categories exposed by the current catalogue queries, not a determination that other records do not exist. Oran's earlier inventory is preserved separately.
