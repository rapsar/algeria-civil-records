# Oran transcription review, 1848–1850

Six Churro 8-bit passes have been consolidated into searchable HTML, Markdown and entry JSON. All 936 saved page readings are included. The five civil registers contain 740 populated drafts and 4,660 catalogue rows with blank act text. The 1849 annual death index has its own table-row export.

| Register | Scans transcribed / discovered | Page readings | Drafts / rows | OCR pages flagged | Reading copies |
| --- | ---: | ---: | ---: | ---: | --- |
| 1848 births | 8 / 70 | 16 | 2 / 146 | 1 | [HTML](../records/oran-1848-births-full/entry-exports/churro-8bit/register.html) · [Markdown](../records/oran-1848-births-full/entry-exports/churro-8bit/register.md) · [JSON](../records/oran-1848-births-full/entry-exports/churro-8bit/entries.json) |
| 1849 births | 57 / 275 | 114 | 136 / 996 | 6 | [HTML](../records/oran-1849-births-full/entry-exports/churro-8bit/register.html) · [Markdown](../records/oran-1849-births-full/entry-exports/churro-8bit/register.md) · [JSON](../records/oran-1849-births-full/entry-exports/churro-8bit/entries.json) |
| 1849 deaths | 118 / 826 | 236 | 267 / 3,210 | 2 | [HTML](../records/oran-1849-deaths-full/entry-exports/churro-8bit/register.html) · [Markdown](../records/oran-1849-deaths-full/entry-exports/churro-8bit/register.md) · [JSON](../records/oran-1849-deaths-full/entry-exports/churro-8bit/entries.json) |
| 1849 annual death index | 15 / 15 | 30 | 810 / 847 | 1 | [HTML](../records/oran-1849-death-index-full/entry-exports/churro-8bit/register.html) · [Markdown](../records/oran-1849-death-index-full/entry-exports/churro-8bit/register.md) · [JSON](../records/oran-1849-death-index-full/entry-exports/churro-8bit/entries.json) |
| 1850 births | 201 / 214 | 402 | 165 / 792 | 136 | [HTML](../records/oran-1850-births-full/entry-exports/churro-8bit/register.html) · [Markdown](../records/oran-1850-births-full/entry-exports/churro-8bit/register.md) · [JSON](../records/oran-1850-births-full/entry-exports/churro-8bit/entries.json) |
| 1850 deaths | 69 / 70 | 138 | 170 / 256 | 1 | [HTML](../records/oran-1850-deaths-full/entry-exports/churro-8bit/register.html) · [Markdown](../records/oran-1850-deaths-full/entry-exports/churro-8bit/register.md) · [JSON](../records/oran-1850-deaths-full/entry-exports/churro-8bit/entries.json) |

Civil-register rows follow the ANOM catalogue and can include multiple references to the same act. Drafts include scan and page references for the text they use. Blank rows retain their available catalogue references. The page flags cover malformed XML, token-limit stops and highly repetitive output. The review screened every saved page for these flags and spot-checked populated drafts. The handwriting audit records direct checks of civil acts and rows from a supplied index image. [Handwriting audit](oran-1848-1850-handwriting-audit.md)

## 1850 births

Churro hit its 8,192-token cap on 135 of 402 pages. Those pages took a median of 224 seconds, compared with 49 seconds for the other 267 pages, and accounted for 8.8 of the 12.5 hours recorded in the OCR timings. The 136 flagged pages include one repetitive output that ended below the cap. The 13 known missing scans came from 12 connection resets and one image rejected as unusually sparse. Twelve catalogue manifests are also absent, so 214 is the number of discovered scans so far. [First flagged page](../records/oran-1850-births-full/entry-exports/churro-8bit/register.html#page-056) · [Run health](../records/oran-1850-births-full/register-health.json) · [Export summary](../records/oran-1850-births-full/entry-exports/churro-8bit/summary.json)

- **Lazare Sedoun.** The draft distinguishes the act on 3 January from the birth on 1 January. The father's given name is unclear in the OCR. [Draft 1](../records/oran-1850-births-full/entry-exports/churro-8bit/register.html#entry-001)
- **Isaac Izavhoui.** The draft opening appears to say 1852 and the declarant's name appears as “Omor Szabouï.” Check the original before using the date or family names. [Draft 79](../records/oran-1850-births-full/entry-exports/churro-8bit/register.html#entry-079)
- **Pauline Lamy.** The year comes out as “cinquante huit soixante” and several phrases in the father's clause are garbled. The act date remains undetermined. [Draft 743](../records/oran-1850-births-full/entry-exports/churro-8bit/register.html#entry-743)

## 1850 deaths

This pass transcribed 69 of 70 known scans. One sparse image, series 00S228 scan 0001, was rejected. One saved page hit the token cap. The export has 170 populated drafts, with identifiable date and name errors still present in some otherwise readable entries. [Flagged page](../records/oran-1850-deaths-full/entry-exports/churro-8bit/register.html#page-049) · [Run health](../records/oran-1850-deaths-full/register-health.json)

- **Gomez, given name absent in the catalogue.** The body concerns a stillborn child and names Marie Gomez as the mother. The OCR reads the 17th both in the opening and in the phrase “hier Dix sept,” so the event day needs checking. [Draft 1](../records/oran-1850-deaths-full/entry-exports/churro-8bit/register.html#entry-001)
- **Yvon Lebars.** The child’s age reads fourteen. The OCR gives one declarant’s age as “Cent Un ans” and garbles the day in the opening. Check the declarant’s age and the act date before extracting them. [Draft 137](../records/oran-1850-deaths-full/entry-exports/churro-8bit/register.html#entry-137)
- **Marie Joséphine Chenivesse.** The text contains an Oran transcription opening and a second opening for the quoted act from Saint-Louis. Those dates refer to different acts of registration. [Draft 255](../records/oran-1850-deaths-full/entry-exports/churro-8bit/register.html#entry-255)

## 1849 annual death index

The export preserves the OCR cells and their source page for 847 candidate table rows. Thirty-seven rows have blank structured fields. This includes the 33 rows on scan 0643 left where OCR split the lines into eight columns. Dates were parsed only from explicit, valid 1849 readings. The export leaves ditto marks, conflicting years and uncertain dates unresolved. Index dates are act dates. The highly repetitive output on scan 0644 right remains in the page readings and contributes no index rows. [Misaligned page](../records/oran-1849-death-index-full/entry-exports/churro-8bit/register.html#page-027) · [Repetitive page](../records/oran-1849-death-index-full/entry-exports/churro-8bit/register.html#page-030)

- **Fernand Gonzalve and André Morin.** The OCR reads 1869 in both rows. The export keeps the original OCR cells and leaves the structured dates blank. There are 24 rows with a year that differs from the index year. [Row 407](../records/oran-1849-death-index-full/entry-exports/churro-8bit/register.html#entry-407) · [Row 572](../records/oran-1849-death-index-full/entry-exports/churro-8bit/register.html#entry-572)
- **Zazoun, act 848.** The OCR reports July. The supplied image shows a ditto mark under September. The structured date is blank and the source conflict is flagged. [Row 847](../records/oran-1849-death-index-full/entry-exports/churro-8bit/register.html#entry-847)

## 1848 births and 1849 civil registers

- **1848 births.** Only eight scans were available. The two populated drafts both span page boundaries. One other page reached the token limit and repeats text. [Draft 32](../records/oran-1848-births-full/entry-exports/churro-8bit/register.html#entry-032) · [Draft 33](../records/oran-1848-births-full/entry-exports/churro-8bit/register.html#entry-033) · [Flagged page](../records/oran-1848-births-full/entry-exports/churro-8bit/register.html#page-006)
- **1849 births, Messaouda Toati.** The body identifies Messaouda but reads the declarant's surname as “Cocté.” Confirm the father’s surname before using the draft to link the family. [Draft 111](../records/oran-1849-births-full/entry-exports/churro-8bit/register.html#entry-111)
- **1849 deaths, Carmen Grau.** The OCR reads “Carmen Grave,” and the age is garbled. The catalogue-to-text match is close to the export’s acceptance threshold. [Draft 1734](../records/oran-1849-deaths-full/entry-exports/churro-8bit/register.html#entry-1734)
- **1849 deaths, Georges Muller.** The draft has a coherent death and registration sequence, with 6 January in the body and 11 January in the opening. The birth locality reads “Maquenau” and needs visual confirmation. [Draft 14](../records/oran-1849-deaths-full/entry-exports/churro-8bit/register.html#entry-014)
