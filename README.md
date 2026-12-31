# Vidhi-AI data pipeline

| Folder | Contents |
|---|---|
| `data/` | Source PDFs: `core`, `notifications`, `circulars`, `public_notices`, `hs_codes/import`, `hs_codes/export` |
| `scrapers/` | The first download scripts, run by hand. The daily update replaces most of them |
| `ingestion/` | Loaders that read the PDFs into the database, and the daily update |
| `schedule/` | System timer that runs the daily update |
| `database/` | `schema.sql`, the complete schema |
| `docs/` | Notes, diagrams and images. The blog post describes the first version |

Notices are named `<number>_<YYYY-MM-DD>.pdf`. The loader takes the number and date from the name.

## Local database

This builds the whole database from the PDFs in this repository. It needs Docker and `uv`.

```bash
docker compose up -d                      # Postgres with pgvector on 127.0.0.1:5433
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install --index-strategy unsafe-best-match -r ingestion/requirements.txt
mkdir -p tessdata
curl -L -o tessdata/eng.traineddata https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata

export DATABASE_URL=postgresql://nirnaya:nirnaya@127.0.0.1:5433/nirnaya
export TESSDATA_DIR=$PWD/tessdata
python ingestion/upload_hs_code_itc_hs_master.py    # HS codes, policies and conditions
python ingestion/ingest_core_p0_p1_p2.py            # laws, notifications, circulars and public notices
```

Add `--check` to either script to read the PDFs and print a report without a database.
Both can be run again: they replace what they loaded before.

## Daily update

`ingestion/daily_update.py` compares the database with the DGFT website and loads what changed:
the HS schedule, notifications, public notices, circulars, and the chapters of the Foreign Trade
Policy and Handbook of Procedures. It keeps the old data and fails if the website returns too little.
A broken reply is tried again, and a problem with the HS schedule does not hold back the notices.

```bash
python ingestion/daily_update.py --check    # only print the changes
python ingestion/daily_update.py            # load them
(cd ingestion && python -m unittest test_daily_update)   # tests, no database or network needed
```

The DGFT website refuses requests from Modal (403), so the update runs on a normal computer and
writes to Supabase. The timer runs it daily at 10:00, or at the next login if the computer was off.
The files in `schedule/` expect the repositories in `~/Pictures/ajit/nirnaya-repos`:

```bash
cp schedule/nirnayo-update* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now nirnayo-update.timer
systemctl --user start --no-block nirnayo-update.service    # run it now
journalctl --user -u nirnayo-update -f                      # watch it, or see why it failed
```

If four tries fail, a message appears on the desktop and stays until it is closed. This needs systemd 254 or newer.
To test the message: `systemctl --user start nirnayo-update-failed.service`.

The Customs Manual and SCOMET list are not covered, so load new versions of those with `ingest_core_p0_p1_p2.py`.
Do not run `upload_hs_code_itc_hs_master.py` after an update: its PDFs are from February 2026.

## Production database (Supabase)

1. Create a project in an **East US** region, close to Modal, which runs the backend.
2. Turn off the Data API in the project settings. The backend connects directly, and the tables
   would otherwise be readable with the public key. `schema.sql` and the backend's `migrate` also turn on
   row level security, which blocks that key even if the Data API is on. Do the same for every new table.
3. Copy the **Session pooler** address from **Connect**, then create the tables and load the data:

```bash
export DATABASE_URL='postgresql://...'
psql "$DATABASE_URL" -f database/schema.sql
python ingestion/upload_hs_code_itc_hs_master.py
python ingestion/ingest_core_p0_p1_p2.py
```

`schema.sql` does not change existing tables, so use a new project rather than one with the old tables.
The free plan has no backups and pauses after a week without activity. Reload from the PDFs if needed.

Known limits: the text of two-column tables in scanned notices can be interleaved, and nothing
marks a circular as amended or withdrawn yet.
