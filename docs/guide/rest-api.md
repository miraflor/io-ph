# REST API

io-ph includes a REST API built with FastAPI (`src/io_ph/api.py`). It serves the same tables and series as the Python package and the command line.

## Running it

```bash
pip install -e '.[api]'
io-ph --missing zero serve-api --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for interactive documentation generated from the code, where every endpoint can be tried in the browser.

## Formats

Every endpoint accepts `format=json` (default) or `format=csv`.

- A table in JSON has the shape `{"meta": {...}, "rows": [...], "cols": [...], "data": [[...], ...]}`: `rows` and `cols` are the item dictionaries (key, code, label, role, concept, sign), and `data` is the grid row by row, with `null` for blank cells. With `layout=long`, a table is a list of cell records.
- A list (registers, groups, panels) in JSON is a list of records.
- CSV tables use the wide layout with two header rows `(key, label)`, unless `layout=long`.

Errors: a request for something that does not exist returns 404 with a message that lists what does exist; a malformed request returns 400 or 422.

## Endpoints

| Endpoint | Parameters | Returns |
| --- | --- | --- |
| `GET /` | | store summary and the list of endpoints |
| `GET /tables` | `year`, `kind` | table register |
| `GET /sectors/{year}` | `level`, `search` | sector list |
| `GET /years/{year}/{kind}` | `level`, `source` (computed, published), `model` (A to D), `million`, `layout` | one table; `kind` as in the CLI: transactions, domestic, imports, coefficients, inverse, make, use-by-industry, supply, use, sut-io |
| `GET /raw` | `table_id`, `file`, `role`, `limit`, `offset` | raw cells, paged |
| `GET /combinations` | `includes_2012`, `includes_1990`, `min_years` | group counts |
| `GET /frontier` | `rule` | best combination per series length |
| `GET /series/groups` | `years`, `rule`, `mapping` | groups, or the sector-to-group mapping |
| `GET /series/table` | `years`, `year`, `kind`, `rule`, `layout` | one year of a series |
| `GET /series/panel` | `years`, `measure`, `rule` | one measure by group and year |
| `GET /issues` | `year`, `severity` | known data problems |
| `GET /checks` | `failed` | build checks |
| `GET /concordance/find` | `text` | concordance units |

## Examples

```bash
curl "http://127.0.0.1:8000/years/2018/transactions?level=16&format=csv" -o tt2018_16.csv
curl "http://127.0.0.1:8000/years/2006/inverse?source=published&layout=long" | head
curl "http://127.0.0.1:8000/series/panel?years=1994,2000,2006,2018&rule=tolerant&measure=exports&format=csv"
curl "http://127.0.0.1:8000/raw?table_id=1990_177_imports_matrix&role=residue"
```

From Python:

```python
import httpx, pandas as pd, io
r = httpx.get("http://127.0.0.1:8000/series/table",
              params={"years": "2006,2018", "year": 2018, "kind": "inverse", "format": "csv"})
L = pd.read_csv(io.StringIO(r.text), header=[0, 1], index_col=[0, 1])
```

## Notes on deployment

The API reads the parquet store into memory on first use (about 11 MB on disk). It has no authentication; put it behind your own gateway if you expose it beyond your machine.
