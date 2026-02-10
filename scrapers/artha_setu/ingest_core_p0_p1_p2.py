import os
import re
import json
import psycopg2
import logging
from pypdf import PdfReader
from dotenv import load_dotenv
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, AcceleratorOptions, AcceleratorDevice
from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
from sentence_transformers import SentenceTransformer

# 1. Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

load_dotenv()

# 2. Setup Accelerator Options specifically for CPU
acc_options = AcceleratorOptions(
    num_threads=8,
    device=AcceleratorDevice.CPU
)

pipeline_options = PdfPipelineOptions()
pipeline_options.accelerator_options = acc_options
pipeline_options.do_ocr = True

converter = DocumentConverter(
    format_options={InputFormat.PDF: PdfFormatOption(
        pipeline_options=pipeline_options,
        backend=PyPdfiumDocumentBackend
    )}
)
model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")

def get_connection():
    return psycopg2.connect(
        user=os.getenv("user"), password=os.getenv("password"),
        host=os.getenv("host"), port=os.getenv("port"), dbname=os.getenv("dbname")
    )

# --- UTILS ---
def extract_date_from_path(path):
    match = re.search(r"(\d{2})/(\d{4})", path)
    return f"{match.group(2)}-{match.group(1)}-01" if match else None

def get_unique_log_key(file_path, base_level):
    parts = file_path.split(os.sep)
    unique_ctx = "_".join(parts[-3:-1]) if len(parts) > 3 else "root"
    return f"{base_level}_{unique_ctx}"

# --- DB LOGGING ---
def check_db_status(cur, filename, unique_key):
    cur.execute("SELECT status FROM hs_pdf_parse_log WHERE filename = %s AND schedule_type = %s", (filename, unique_key))
    res = cur.fetchone()
    return res[0] if res else None

def update_db_status(cur, filename, unique_key, status, error=None):
    cur.execute("""
        INSERT INTO hs_pdf_parse_log (filename, schedule_type, status, error, parsed_at)
        VALUES (%s, %s, %s, %s, now())
        ON CONFLICT (filename, schedule_type) DO UPDATE SET status = %s, error = %s, parsed_at = now()
    """, (filename, unique_key, status, error, status, error))

# --- CORE INGESTION LOGIC ---
def ingest_file(file_path, base_level, is_huge=False):
    conn = None
    result = None # Track result globally within function for finally block
    try:
        conn = get_connection()
        cur = conn.cursor()
        filename = os.path.basename(file_path)
        unique_key = get_unique_log_key(file_path, base_level)

        if check_db_status(cur, filename, unique_key) == 'completed':
            logger.info(f"⏭️  Already in DB: {filename}")
            return

        logger.info(f"🚀 Processing {'HUGE ' if is_huge else ''}file: {filename}")
        update_db_status(cur, filename, unique_key, 'processing')
        conn.commit()

        eff_date = extract_date_from_path(file_path)

        if is_huge:
            log_file = f"{file_path}_shard_progress.txt"
            total_pages = len(PdfReader(file_path).pages)

            # --- FIX: Initialize variables outside the 'if exists' block ---
            start_page = 0
            parent_id = None

            if os.path.exists(log_file):
                with open(log_file, "r") as f:
                    lines = [l.strip() for l in f.readlines() if l.strip()]
                    for line in lines:
                        if "PARENT_ID" in line:
                            parent_id = line.split(",")[1]
                        if "PROGRESS" in line:
                            start_page = int(line.split(",")[1])

            if not parent_id:
                cur.execute("INSERT INTO knowledge_base (content, doc_level, effective_date) VALUES (%s, %s, %s) RETURNING id",
                           (f"DOC_ROOT: {filename}", base_level, eff_date))
                parent_id = str(cur.fetchone()[0])
                with open(log_file, "w") as f: f.write(f"PARENT_ID,{parent_id}\n")
                conn.commit()

            shard_size = 50
            for p in range(start_page, total_pages, shard_size):
                p_end = min(p + shard_size, total_pages)
                logger.info(f"  ∟ Shard: Pages {p+1} to {p_end}")

                result = converter.convert(file_path, page_range=[p+1, p_end])
                if not result or not result.document:
                    raise ValueError(f"Shard conversion failed for {p+1}-{p_end}")

                markdown = result.document.export_to_markdown()
                chunks = [c.strip() for c in markdown.split("\n\n") if len(c.strip()) > 100]

                for chunk in chunks:
                    vec = model.encode(chunk).tolist()
                    cur.execute("INSERT INTO knowledge_base (content, embedding, doc_level, parent_id, effective_date) VALUES (%s, %s, %s, %s, %s)",
                               (chunk, vec, base_level, parent_id, eff_date))

                with open(log_file, "a") as f: f.write(f"PROGRESS,{p_end}\n")

                # Cleanup backend for shard
                if hasattr(result, 'input') and result.input and hasattr(result.input, '_backend'):
                    if result.input._backend:
                        result.input._backend.unload()
                conn.commit()

            if os.path.exists(log_file): os.remove(log_file)

        else:
            result = converter.convert(file_path)
            if not result or not result.document:
                raise ValueError("Conversion failed: result or document is None")

            markdown = result.document.export_to_markdown()
            cur.execute("INSERT INTO knowledge_base (content, doc_level, effective_date) VALUES (%s, %s, %s) RETURNING id",
                       (f"DOC_ROOT: {filename}", base_level, eff_date))
            parent_id = str(cur.fetchone()[0])

            chunks = [c.strip() for c in markdown.split("\n\n") if len(c.strip()) > 100]
            for chunk in chunks:
                vec = model.encode(chunk).tolist()
                cur.execute("INSERT INTO knowledge_base (content, embedding, doc_level, parent_id, effective_date) VALUES (%s, %s, %s, %s, %s)",
                           (chunk, vec, base_level, parent_id, eff_date))

        update_db_status(cur, filename, unique_key, 'completed')
        conn.commit()
        logger.info(f"✅ Completed: {filename}")

    except Exception as e:
        logger.error(f"❌ Failed {filename}: {str(e)}")
        if conn:
            update_db_status(cur, filename, unique_key, 'failed', str(e))
            conn.commit()
    finally:
        # HARDENED CLEANUP: Safely check every level of the object tree
        try:
            if result and hasattr(result, 'input') and result.input:
                if hasattr(result.input, '_backend') and result.input._backend:
                    result.input._backend.unload()
        except Exception as cleanup_err:
            logger.debug(f"Silent cleanup warning: {cleanup_err}")

        if conn:
            cur.close()
            conn.close()

def run_suite(base_dir, level, is_huge_dir=False):
    if not os.path.exists(base_dir):
        logger.warning(f"⚠️ Directory not found: {base_dir}")
        return
    for root, _, files in os.walk(base_dir):
        for f in files:
            if f.endswith(".pdf"):
                f_path = os.path.join(root, f)
                is_huge = is_huge_dir or os.path.getsize(f_path) > 10 * 1024 * 1024
                ingest_file(f_path, level, is_huge)

if __name__ == "__main__":
    # Ensure folders exist relative to execution point
    run_suite("./data/P0_Core", "p0", is_huge_dir=True)
    run_suite("./data/p1_notifications", "p1")
    run_suite("./data/p2_circulars", "p2")
    run_suite("./data/p2_public_notices", "p2_pn")