# Notice for the seed data (spec/seed/seed.json)

`seed.json` holds a small extract of real search queries, product titles and relevance labels from two public data sets. It is used only
to make about a fifth of the demo shop's catalog and queries look real. Prices are not in either data set, so the shop invents them.
The extract was made with `tools/make_seed.py`. Items were filtered by keyword into five categories and shortened to a few fields; titles
and queries are otherwise unchanged (including their typos).

| Data set | Used for | Licence | Source |
|---|---|---|---|
| **Amazon Shopping Queries Dataset (ESCI)** | Queries, product titles and brands, and the labels Exact, Substitute, Complement, Irrelevant for all five categories | Apache License 2.0 | https://github.com/amazon-science/esci-data |
| **WANDS (Wayfair ANnotation DataSet)** | Queries, product names and the labels Exact, Partial, Irrelevant, mostly for Home | MIT License | https://github.com/wayfair/WANDS |

The full licence texts, as published in the two repositories, are in this folder: `LICENSE-ESCI-Apache-2.0.txt` and
`LICENSE-WANDS-MIT.txt` (the WANDS file names its copyright holder as `ecir2022`; the ESCI data are published by Amazon). Both
data sets are used here under those licences. See also `THIRD_PARTY_NOTICES.md` at the repository root. The Amazon Reviews 2023 data were **not** used, because
their licence could not be verified.
