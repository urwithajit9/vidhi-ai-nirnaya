# Building Artha-Setu: From Messy PDFs to AI-Ready Knowledge

## The Problem: Dark Data in Regulated Industries

Imagine you're an import-export business trying to figure out if the customs duty on electronic components changed last month. You open the Directorate General of Foreign Trade (DGFT) website and find yourself staring at hundreds of PDF notifications—dense, table-heavy documents scattered across multiple pages with no search functionality.

**This is the reality for thousands of businesses operating in regulated industries.**

Government bodies like DGFT and CBIC (Central Board of Indirect Taxes and Customs) release critical policy updates as PDF circulars. These documents contain vital information about:
- Duty rate changes
- Export/import restrictions
- Special exemptions and schemes
- Compliance requirements

But here's the problem: **PDFs are designed for humans to read, not for machines to search.** This "dark data" sits locked away, inaccessible to modern AI systems that could help businesses make faster, better-informed decisions.

Enter **Artha-Setu** (Sanskrit for "Bridge to Meaning")—our compliance-first data pipeline that transforms government notifications into an AI-ready knowledge base.

---

## What You'll Learn

In this guide, we'll build a production-grade **Retrieval-Augmented Generation (RAG)** system from scratch. By the end, you'll understand:

1. **What RAG is** and why it matters for domain-specific AI
2. How to **scrape dynamic government websites** (the right way)
3. How to **parse complex PDFs** while preserving table structures
4. How to **generate semantic embeddings** for intelligent search
5. How to **store and query vector data** at scale using Supabase

Whether you're building a compliance assistant, legal research tool, or any system that needs to understand unstructured documents, this architecture applies.

---

## Part 1: Understanding RAG (Retrieval-Augmented Generation)

### The LLM Knowledge Problem

Large Language Models like GPT-4 or Claude are incredibly powerful, but they have three fundamental limitations:

1. **Knowledge Cutoff**: They only know information from their training data
2. **No Private Data**: They can't access your company's internal documents
3. **Hallucination Risk**: They sometimes generate plausible-sounding but incorrect information

**RAG solves all three problems** by combining:
- **Retrieval**: Finding relevant information from your custom knowledge base
- **Augmentation**: Adding that context to the LLM's prompt
- **Generation**: Letting the LLM answer based on your actual data

### The RAG Architecture

```mermaid
graph LR
    A[User Question] --> B[Find Relevant Docs]
    B --> C[Retrieve from Vector DB]
    C --> D[Add Context to Prompt]
    D --> E[LLM Generates Answer]
    E --> F[Grounded Response]

    style C fill:#dfd
    style E fill:#bbf
```

**Key Insight**: Instead of asking the LLM to "know everything," we ask it to "understand what we give it." This grounds responses in factual documents.

---

## Part 2: The Artha-Setu Pipeline

Our system follows a three-phase architecture:

```mermaid
graph TD
    classDef source fill:#f9f,stroke:#333,stroke-width:2px;
    classDef local fill:#bbf,stroke:#333,stroke-width:2px;
    classDef cloud fill:#dfd,stroke:#333,stroke-width:2px;

    subgraph "Phase 1: Harvesting"
        DGFT["DGFT Notifications Page"]:::source
        Harvester["baseline_harvester.py<br/>(Playwright)"]:::local
        PDF_Store[("./baseline_data/*.pdf")]:::local
    end

    subgraph "Phase 2: Processing"
        Parser["Docling Parser<br/>(PDF to Markdown)"]:::local
        Embedder["Sentence-Transformers<br/>(all-MiniLM-L6-v2)"]:::local
    end

    subgraph "Phase 3: Storage"
        DB[(PostgreSQL + pgvector)]:::cloud
    end

    DGFT -->|Scrape| Harvester
    Harvester -->|Save| PDF_Store
    PDF_Store -->|Parse| Parser
    Parser -->|Embed| Embedder
    Embedder -->|Store| DB
```

Let's build each phase step-by-step.

---

## Part 3: Setting Up Your Environment

We'll use **`uv`**—a modern Python package manager that's 10-100x faster than pip and provides perfect reproducibility.

### Install uv

```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### Create Project Structure

```bash
mkdir artha-setu && cd artha-setu
mkdir scrapers/artha_setu baseline_data

# Create virtual environment
uv venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### Install Dependencies

```bash
# Core libraries
uv pip install \
  playwright \
  docling \
  sentence-transformers \
  psycopg2-binary \
  python-dotenv

# Install browser for Playwright
uv run playwright install chromium
```

**Why these tools?**

- **Playwright**: Handles JavaScript-heavy websites (government portals use dynamic tables)
- **Docling**: IBM's PDF parser that preserves complex table structures
- **sentence-transformers**: Generates semantic embeddings locally (no API costs)
- **psycopg2**: PostgreSQL adapter for database operations
- **python-dotenv**: Manages environment variables securely

---

## Part 4: Phase 1 - The Harvester (Web Scraping)

Government websites don't offer APIs, so we need to scrape them respectfully.

### Understanding the Challenge

The DGFT notification page uses:
- JavaScript-rendered tables (vanilla requests won't work)
- Dynamic download links (require browser interaction)
- Rate limiting (we need to be polite)

### The Code: `baseline_harvester.py`

```python
# scrapers/artha_setu/baseline_harvester.py
import os
import time
from playwright.sync_api import sync_playwright

# Configuration
BASE_URL = "https://www.dgft.gov.in/CP/?opt=notification"
DOWNLOAD_DIR = "./baseline_data"

if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

def download_dgft_baseline():
    with sync_playwright() as p:
        # Launch browser (headless=True for production)
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        print(f"🌐 Navigating to {BASE_URL}...")
        page.goto(BASE_URL, wait_until="networkidle")

        # Wait for JavaScript to render the table
        page.wait_for_selector("table.table")

        # Get all table rows
        rows = page.query_selector_all("tr")
        print(f"📊 Found {len(rows)} potential documents")

        # Process top 20 for baseline (adjust for production)
        for i, row in enumerate(rows[1:21]):
            try:
                # Find download link and title
                download_link = row.query_selector("a:has-text('Download')")
                title_cell = row.query_selector("td:nth-child(4)")

                if download_link and title_cell:
                    # Clean filename
                    title = title_cell.inner_text().strip()[:50]
                    title = title.replace(" ", "_").replace("/", "-")

                    # Trigger download
                    with page.expect_download() as download_info:
                        download_link.click()

                    download = download_info.value
                    file_path = os.path.join(DOWNLOAD_DIR, f"{title}.pdf")
                    download.save_as(file_path)

                    print(f"✅ Saved: {file_path}")

                    # Be polite to the server
                    time.sleep(1)

            except Exception as e:
                print(f"⚠️ Skipping row {i}: {e}")

        browser.close()

if __name__ == "__main__":
    download_dgft_baseline()
```

### Run the Harvester

```bash
uv run python scrapers/artha_setu/baseline_harvester.py
```

**What happens:**
1. Playwright launches a real browser
2. Navigates to DGFT and waits for JavaScript to load
3. Extracts download links from the table
4. Downloads each PDF with a cleaned filename
5. Adds 1-second delays to avoid overwhelming the server

**Production Tip**: For continuous monitoring, wrap this in a scheduled job (cron/GitHub Actions) and add duplicate detection.

---

## Part 5: Phase 2 - PDF Parsing & Embedding

Now we have PDFs. But LLMs can't read PDFs directly—they need **text** and **context**.

### Why Not Just Use PyPDF2?

Simple PDF extractors fail on government documents because:
- **Tables become garbled text** (columns merge, headers disappear)
- **Headers/footers pollute content**
- **Multi-column layouts get scrambled**

**Docling** (from IBM Research) solves this by:
- Using layout analysis to detect tables
- Preserving structure during Markdown conversion
- Handling complex formatting gracefully

### Understanding Vector Embeddings

Before we code, understand this concept:

**Vector embeddings convert text into numbers that capture semantic meaning.**

```
"Import duty increased" → [0.23, -0.45, 0.67, ..., 0.12]  (384 numbers)
"Customs tax raised"   → [0.25, -0.43, 0.69, ..., 0.14]  (very similar!)
"Weather forecast"     → [-0.78, 0.12, -0.34, ..., 0.89] (very different)
```

When a user asks "Did duty rates change?", we:
1. Convert their question to a vector
2. Find documents with similar vectors (cosine similarity)
3. Feed those documents to the LLM as context

### The Code: `ingest_baseline.py`

```python
# scrapers/artha_setu/ingest_baseline.py
import os
import json
import psycopg2
from dotenv import load_dotenv
from docling.document_converter import DocumentConverter
from sentence_transformers import SentenceTransformer

load_dotenv()

# --- CONFIGURATION ---
# Database connection (we'll set this up next)
USER = os.getenv("DB_USER")
PASSWORD = os.getenv("DB_PASSWORD")
HOST = os.getenv("DB_HOST")
PORT = os.getenv("DB_PORT")
DBNAME = os.getenv("DB_NAME")

# --- INITIALIZE TOOLS ---
converter = DocumentConverter()
model = SentenceTransformer("all-MiniLM-L6-v2")  # 384-dimensional embeddings

def ingest_pdfs(directory):
    """Process all PDFs in directory and upload to vector database"""

    # Connect to database
    conn = psycopg2.connect(
        user=USER, password=PASSWORD,
        host=HOST, port=PORT, dbname=DBNAME
    )
    cur = conn.cursor()

    for filename in os.listdir(directory):
        if not filename.endswith(".pdf"):
            continue

        print(f"📄 Processing: {filename}")
        pdf_path = os.path.join(directory, filename)

        # Step 1: PDF → Markdown (preserves tables)
        result = converter.convert(pdf_path)
        markdown = result.document.export_to_markdown()

        # Step 2: Split into chunks (simple paragraph split)
        # Production: Use recursive splitting with overlap
        chunks = [c.strip() for c in markdown.split("\n\n") if len(c.strip()) > 50]

        print(f"  └─ Generated {len(chunks)} chunks")

        for idx, chunk in enumerate(chunks):
            # Step 3: Generate embedding vector
            vector = model.encode(chunk).tolist()

            # Step 4: Prepare metadata
            metadata = {
                "source": filename,
                "chunk_index": idx,
                "type": "baseline"
            }

            # Step 5: Insert into database
            cur.execute(
                """
                INSERT INTO knowledge_base (content, metadata, embedding)
                VALUES (%s, %s, %s)
                """,
                (chunk, json.dumps(metadata), vector)
            )

        conn.commit()
        print(f"✅ Finished {filename}")

    cur.close()
    conn.close()

if __name__ == "__main__":
    # Force CPU mode if GPU issues occur
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    ingest_pdfs("./baseline_data")
```

---

## Part 6: Setting Up Supabase (Vector Database)

### Why Supabase?

**Supabase = PostgreSQL + pgvector extension + managed infrastructure**

Alternatives like Pinecone/Weaviate cost $$$ and add complexity. With Supabase:
- Store vectors AND metadata in one database
- Use SQL for complex queries
- Scale to millions of vectors
- Free tier: 500MB storage, 2GB bandwidth

### Create Your Database

1. **Sign up** at [supabase.com](https://supabase.com)
2. **Create a new project** (choose a region close to your users)
3. **Enable pgvector**:

```sql
-- Run in SQL Editor
CREATE EXTENSION IF NOT EXISTS vector;
```

4. **Create the table**:

```sql
CREATE TABLE knowledge_base (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  content text NOT NULL,
  metadata jsonb NOT NULL,
  embedding vector(384) NOT NULL,  -- Matches all-MiniLM-L6-v2 dimensions
  created_at timestamptz DEFAULT now()
);

-- Create index for fast similarity search
CREATE INDEX ON knowledge_base
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);
```

### Get Connection Details

Go to **Settings → Database** and copy the "Connection Pooler" URI.

**Critical**: Use **port 6543** (Supavisor Pooler), not 5432. This avoids IPv4/IPv6 conflicts.

### Create `.env` File

```bash
# .env
DB_USER=postgres
DB_PASSWORD=your-password-here
DB_HOST=aws-0-us-west-1.pooler.supabase.com
DB_PORT=6543
DB_NAME=postgres
```

**Never commit `.env` to Git!** Add it to `.gitignore`.

---

## Part 7: Running the Ingestion Pipeline

Now let's put it all together.

```bash
# Step 1: Scrape PDFs (if you haven't already)
uv run python scrapers/artha_setu/baseline_harvester.py

# Step 2: Ingest into vector database
export CUDA_VISIBLE_DEVICES=""  # Force CPU mode
uv run python scrapers/artha_setu/ingest_baseline.py
```

**What you'll see:**

```
📄 Processing: DGFT_Notification_01_2025.pdf
  └─ Generated 47 chunks
✅ Finished DGFT_Notification_01_2025.pdf
📄 Processing: CBIC_Circular_12_2024.pdf
  └─ Generated 32 chunks
✅ Finished CBIC_Circular_12_2024.pdf
```

### Verify in Supabase

```sql
-- Check record count
SELECT COUNT(*) FROM knowledge_base;

-- View sample record
SELECT
  content::text,
  metadata->>'source' as source,
  embedding[1:5] as sample_vector  -- First 5 dimensions
FROM knowledge_base
LIMIT 1;
```

---

## Part 8: Querying Your Knowledge Base

Let's test semantic search!

### Basic Similarity Search

```python
# test_search.py
import os
from sentence_transformers import SentenceTransformer
import psycopg2
from dotenv import load_dotenv

load_dotenv()

model = SentenceTransformer("all-MiniLM-L6-v2")
conn = psycopg2.connect(
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME")
)

def search(query, limit=5):
    """Find most relevant documents for a query"""

    # Convert query to vector
    query_vector = model.encode(query).tolist()

    cur = conn.cursor()
    cur.execute(
        """
        SELECT
          content,
          metadata->>'source' as source,
          1 - (embedding <=> %s::vector) as similarity
        FROM knowledge_base
        ORDER BY embedding <=> %s::vector
        LIMIT %s
        """,
        (query_vector, query_vector, limit)
    )

    results = cur.fetchall()
    cur.close()

    return results

# Test it!
results = search("Are there any duty exemptions for electronic imports?")

for content, source, similarity in results:
    print(f"\n📄 {source} (Similarity: {similarity:.3f})")
    print(f"{content[:200]}...")
```

**The Magic**: Even though you didn't search for exact keywords, the system understands that "duty exemptions" relates to "customs concessions" and "tariff reductions" semantically.

---

## Part 9: Production Improvements

Our baseline works, but here's how to make it production-ready:

### 1. Better Chunking Strategy

```python
from langchain.text_splitter import RecursiveCharacterTextSplitter

splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,  # Smaller chunks = more precise retrieval
    chunk_overlap=50,  # Overlap prevents context loss
    separators=["\n\n", "\n", ". ", " "]
)

chunks = splitter.split_text(markdown)
```

### 2. Metadata Enrichment

```python
metadata = {
    "source": filename,
    "notification_number": extract_notification_number(filename),
    "year": extract_year(filename),
    "department": "DGFT",  # or "CBIC"
    "chunk_index": idx,
    "total_chunks": len(chunks)
}
```

### 3. Incremental Updates

```python
def get_existing_sources(cur):
    """Check which PDFs are already ingested"""
    cur.execute("SELECT DISTINCT metadata->>'source' FROM knowledge_base")
    return {row[0] for row in cur.fetchall()}

def ingest_pdfs(directory):
    conn = psycopg2.connect(...)
    cur = conn.cursor()

    existing = get_existing_sources(cur)

    for filename in os.listdir(directory):
        if filename in existing:
            print(f"⏭️ Skipping {filename} (already ingested)")
            continue

        # ... rest of ingestion logic
```

### 4. Error Handling & Logging

```python
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('ingestion.log'),
        logging.StreamHandler()
    ]
)

try:
    result = converter.convert(pdf_path)
except Exception as e:
    logging.error(f"Failed to parse {filename}: {e}")
    continue
```

### 5. Hybrid Search (Vector + Keyword)

```sql
-- Combine semantic search with traditional keyword search
SELECT
  content,
  metadata->>'source' as source,
  (
    (1 - (embedding <=> %s::vector)) * 0.7 +  -- Semantic weight
    ts_rank(to_tsvector('english', content), query) * 0.3  -- Keyword weight
  ) as combined_score
FROM knowledge_base,
     to_tsquery('english', %s) query
WHERE to_tsvector('english', content) @@ query
ORDER BY combined_score DESC
LIMIT 10;
```

---

## Common Pitfalls & Solutions

### Issue 1: CUDA Errors

**Problem**: `RuntimeError: CUDA error: no kernel image is available`

**Cause**: Mismatch between PyTorch version and CUDA driver

**Solution**:
```bash
export CUDA_VISIBLE_DEVICES=""  # Force CPU mode
```

### Issue 2: Connection Refused

**Problem**: `psycopg2.OperationalError: could not connect to server`

**Cause**: IPv6 restriction or wrong port

**Solution**: Use Supavisor Pooler (port 6543) instead of direct connection (port 5432)

### Issue 3: JSON Serialization Error

**Problem**: `TypeError: can't adapt type 'dict'`

**Cause**: psycopg2 doesn't auto-serialize Python dicts to JSONB

**Solution**:
```python
import json
cur.execute(
    "INSERT INTO ... VALUES (%s, %s, %s)",
    (chunk, json.dumps(metadata), vector)  # ← json.dumps()
)
```

### Issue 4: Slow Ingestion

**Problem**: Processing 100 PDFs takes hours

**Solution**: Batch inserts + connection pooling
```python
from psycopg2 import extras

# Collect batch
batch = [(chunk, json.dumps(meta), vector) for ...]

# Insert in one query
extras.execute_batch(
    cur,
    "INSERT INTO knowledge_base (content, metadata, embedding) VALUES (%s, %s, %s)",
    batch,
    page_size=100
)
```

---

## What's Next?

You now have a working RAG pipeline! Here's how to extend it:

1. **Build the Chat Interface**: Connect to Claude/GPT with retrieved context
2. **Add Real-Time Updates**: Schedule daily scrapes for new notifications
3. **Implement Caching**: Store common queries to reduce API costs
4. **Add Access Control**: Filter results by user permissions
5. **Monitor Quality**: Track retrieval accuracy with user feedback

---

## Conclusion

We've journeyed from messy government PDFs to a production-ready AI knowledge base. You've learned:

✅ How RAG bridges LLM limitations with custom data
✅ Respectful web scraping with Playwright
✅ PDF parsing that preserves complex tables
✅ Semantic search using vector embeddings
✅ Scalable storage with Supabase + pgvector

**The real power of Artha-Setu isn't just technical—it's the bridge it creates between inaccessible regulations and the businesses that depend on them.**

Whether you're building compliance tools, legal research assistants, or knowledge management systems, this architecture adapts. The principles remain the same: **harvest, parse, embed, search, augment**.

---

## Resources

- **Code Repository**: [GitHub - Artha-Setu](#)
- **Supabase Vector Guide**: [Watch Tutorial](https://www.youtube.com/watch?v=VLeABpEYH7Q)
- **Docling Documentation**: [IBM Research](https://github.com/DS4SD/docling)
- **Sentence Transformers**: [Models Overview](https://www.sbert.net/docs/pretrained_models.html)

---

**Questions? Found this helpful?** Connect with us to discuss RAG implementations for regulated industries.

*Built with ❤️ by the Vidhi AI team*