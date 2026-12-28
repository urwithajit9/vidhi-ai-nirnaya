# Vidhi-AI data pipeline

| Folder | Contents |
|---|---|
| `data/` | Source PDFs: `core`, `notifications`, `circulars`, `public_notices`, `hs_codes/import`, `hs_codes/export` |
| `scrapers/` | Scripts that download the PDFs |
| `ingestion/` | Loaders that read the PDFs into the database |
| `database/` | `schema.sql`, the complete schema |
| `docs/` | Notes, diagrams and images. The blog post describes the first version |

Notices are named `<number>_<YYYY-MM-DD>.pdf`. The loader takes the number and date from the name.

## Local database

This builds the whole database from the PDFs in this repository. It needs Docker and `uv`.

```bash
docker compose up -d                      # Postgres with pgvector on 127.0.0.1:5433
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r ingestion/requirements.txt
mkdir -p tessdata
curl -L -o tessdata/eng.traineddata https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata

export DATABASE_URL=postgresql://nirnaya:nirnaya@127.0.0.1:5433/nirnaya
export TESSDATA_DIR=$PWD/tessdata
python ingestion/upload_hs_code_itc_hs_master.py    # HS codes, policies and conditions
python ingestion/ingest_core_p0_p1_p2.py            # laws, notifications, circulars and public notices
```

Add `--check` to either script to read the PDFs and print a report without a database.
Both can be run again: they replace what they loaded before.

Known limits: the text of two-column tables in scanned notices can be interleaved, and nothing
marks a circular as amended or withdrawn yet.
