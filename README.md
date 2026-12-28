## Local database

This builds the whole database from the PDFs in this repository. It needs Docker and `uv`.

```bash
docker compose up -d                      # Postgres with pgvector on 127.0.0.1:5433
cd scrapers/artha_setu
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r requirements-ingest.txt
mkdir -p tessdata
curl -L -o tessdata/eng.traineddata https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata

export DATABASE_URL=postgresql://nirnaya:nirnaya@127.0.0.1:5433/nirnaya
export TESSDATA_DIR=$PWD/tessdata
python upload_hs_code_itc_hs_master.py    # HS codes, policies and conditions
python ingest_core_p0_p1_p2.py            # laws, notifications, circulars and public notices
```

Add `--check` to either script to read the PDFs and print a report without a database.
Both can be run again: they replace what they loaded before.

Known limits: the text of two-column tables in scanned notices can be interleaved, and nothing
marks a circular as amended or withdrawn yet.

---

## 🌿 Artha-Setu: Ingestion & Baseline Setup

This document outlines the setup and execution of the **Artha-Setu** ingestion pipeline, which harvests trade notifications (DGFT/CBIC) and stores them as searchable vectors in **Supabase**.

```mermaid
graph TD
    %% Define Styles
    classDef source fill:#f9f,stroke:#333,stroke-width:2px;
    classDef local fill:#bbf,stroke:#333,stroke-width:2px;
    classDef cloud fill:#dfd,stroke:#333,stroke-width:2px;

    subgraph "External Sources (P0)"
        DGFT["DGFT Notifications Page"]:::source
        CBIC["CBIC Circulars Page"]:::source
    end

    subgraph "Local Computer (Phase 1)"
        Harvester["baseline_harvester.py<br/>(Playwright)"]:::local
        PDF_Store[("./baseline_data/*.pdf")]:::local

        subgraph "Ingestion Pipeline (ingest_baseline.py)"
            Parser["Docling Parser<br/>(PDF to Markdown)"]:::local
            Embedder["Sentence-Transformers<br/>(all-MiniLM-L6-v2)"]:::local
        end
    end

    subgraph "Supabase Cloud"
        DB[(PostgreSQL + pgvector)]:::cloud
        Pooler["Supavisor Pooler<br/>(Port 6543)"]:::cloud
    end

    %% Data Flow
    DGFT -->|Crawl & Download| Harvester
    CBIC -->|Crawl & Download| Harvester
    Harvester -->|Save| PDF_Store

    PDF_Store -->|Batch Process| Parser
    Parser -->|Markdown Text| Embedder

    %% FIX: Wrapped labels in quotes to handle parentheses
    Embedder -->|"Vector (384-dim)"| Pooler

    Parser -->|"Metadata & Content"| Pooler
    Pooler -->|"IPv4 Safe Tunnel"| DB
```
---

### 🚀 1. Environment Setup

We use `uv` for lightning-fast dependency management and environment isolation.

1. **Initialize the Environment:**
```bash
# Create the virtual environment
uv venv .venv
source .venv/bin/activate

```


2. **Install Packages:**
```bash
uv pip install docling sentence-transformers psycopg2-binary playwright python-dotenv

```


3. **Install Browser Binaries:**
Playwright requires a Chromium engine to render government websites.
```bash
uv run playwright install chromium

```



---

### 🕸️ 2. Scraping (Baseline Harvester)

The harvester navigates to the DGFT/CBIC notification pages and downloads the last 12 months of PDF documents.

* **Logic:** Uses Playwright to handle JavaScript-heavy tables and trigger secure downloads.
* **Run command:**
```bash
uv run python scrapers/artha_setu/baseline_harvester.py

```


* **Storage:** Raw PDFs are saved to `./baseline_data/`.

---

### 🏗️ 3. Supabase Configuration

Before ingesting, ensure your Supabase instance is ready for vector operations.

1. **Enable pgvector:** Run `CREATE EXTENSION IF NOT EXISTS vector;` in the SQL Editor.
2. **Create Schema:**
```sql
CREATE TABLE knowledge_base (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  content text,
  metadata jsonb,
  embedding vector(384) -- Matches 'all-MiniLM-L6-v2' dimensions
);

```


3. **Connection:** Use the **Supavisor (Pooler)** connection string (port 6543) in your `.env` to avoid IPv4/IPv6 connection issues.

---

### 📥 4. Ingestion (PDF to Vector)

The ingestion script converts PDFs into Markdown chunks and generates semantic embeddings.

1. **Processing:** `Docling` parses the PDF, preserving table structures.
2. **Embedding:** `Sentence-Transformers` (local) generates a 384-dimension vector for each chunk.
3. **Upload:** Data is pushed to Supabase using `psycopg2`.
4. **Run command:**
```bash
# Force CPU mode if you face CUDA errors
export CUDA_VISIBLE_DEVICES=""
uv run python scrapers/artha_setu/ingest_baseline.py

```



---

### 🛠️ Troubleshooting

| Issue | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError` | Conda vs Venv conflict | Use `uv run python` or absolute path `./.venv/bin/python`. |
| `cudaErrorNoKernelImage` | GPU/Torch version mismatch | Set `export CUDA_VISIBLE_DEVICES=""` to use CPU. |
| `can't adapt type 'dict'` | Psycopg2 JSON formatting | Use `json.dumps(metadata)` before inserting into the query. |
| `Connection Refused` | IPv6 restricted network | Switch to the **Supavisor Pooler** URI provided in Supabase settings. |

---

**Would you like me to now generate the code for the "Nirnaya" Search API so we can start querying this data through the chat interface?**

[Supabase Vector Store Guide](https://www.youtube.com/watch?v=VLeABpEYH7Q)

This video is highly relevant as it explains the specific steps for setting up and using vector stores with Supabase, which directly mirrors the database configuration steps you just completed for Artha-Setu.