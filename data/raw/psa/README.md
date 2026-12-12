# PSA source files

The input-output and supply-use files of the Philippine Statistics Authority (PSA) and the agencies before it, organised by benchmark year. They are kept exactly as received and are never edited; the build reads them and writes `data/processed`.

They came in the archives `IO_tables.zip` and `IO_data_new.zip`. Every distinct file is kept once:

- `IO_data_new.zip` duplicated `IO_tables.zip` except for `2018/2018 Supply and Use Tables.xlsx`, which comes from `IO_data_new.zip`.
- The 2012 files ending in `_1` were byte-identical copies and were left out.
- Excel owner lock files (`~$...`) were left out.

Sizes, checksums and the use of each file are listed in [`docs/data/sources.md`](../../../docs/data/sources.md). Cite PSA as the source of the data, and check PSA's terms of use before redistributing these files.
