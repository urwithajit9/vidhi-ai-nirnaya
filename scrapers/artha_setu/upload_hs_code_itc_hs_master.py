import os
import re
import psycopg2
import pdfplumber
from psycopg2.extras import Json

from dotenv import load_dotenv

load_dotenv()

# ----------------------------
# Regex
# ----------------------------
CHAPTER_RE = re.compile(r"^Chapter\s+(\d{2})\s+(.*)", re.IGNORECASE)
HS_ONLY_RE = re.compile(r"^(\d{4}|\d{6}|\d{8})$")
HS_WITH_TEXT_RE = re.compile(r"^(\d{4}|\d{6}|\d{8})\s+(.*)")
POLICY_RE = re.compile(r"\b(Restricted|Free|Prohibited|STE)\b", re.IGNORECASE)

# ----------------------------
# DB CONFIG
# ----------------------------
DB_CONFIG = {
    "user": os.getenv("user"),
    "password": os.getenv("password"),
    "host": os.getenv("host"),
    "port": os.getenv("port"),
    "dbname": os.getenv("dbname"),
}

# ----------------------------
# Helpers
# ----------------------------
def clean(text):
    return " ".join(text.split()).strip() if text else ""

def detect_policy(text):
    m = POLICY_RE.search(text)
    return m.group(1).capitalize() if m else ""

# ----------------------------
# Parse Log
# ----------------------------
def is_parsed(conn, filename, schedule_type):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT 1 FROM hs_pdf_parse_log
            WHERE filename=%s AND schedule_type=%s AND status='success'
        """, (filename, schedule_type))
        return cur.fetchone() is not None

def mark_success(conn, filename, schedule_type):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO hs_pdf_parse_log (filename, schedule_type, status)
            VALUES (%s, %s, 'success')
            ON CONFLICT (filename, schedule_type)
            DO UPDATE SET status='success', parsed_at=now(), error=NULL
        """, (filename, schedule_type))

def mark_failed(conn, filename, schedule_type, error):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO hs_pdf_parse_log (filename, schedule_type, status, error)
            VALUES (%s, %s, 'failed', %s)
            ON CONFLICT (filename, schedule_type)
            DO UPDATE SET status='failed', parsed_at=now(), error=%s
        """, (filename, schedule_type, error, error))

# ----------------------------
# Parser
# ----------------------------
def parse_itc_hs(pdf_path):
    rows = []
    current_chapter = None
    buffer = None

    def flush():
        nonlocal buffer
        if buffer and current_chapter:
            policy = detect_policy(buffer["text"])
            rows.append({
                "hs_code": buffer["hs_code"],
                "description": clean(buffer["text"].replace(policy, "")),
                "policy": policy,
                "chapter": current_chapter,
                "page": buffer["page"]
            })
        buffer = None

    with pdfplumber.open(pdf_path) as pdf:
        for page_no, page in enumerate(pdf.pages, 1):
            text = page.extract_text()
            if not text:
                continue

            for raw in text.split("\n"):
                line = clean(raw)
                if not line:
                    continue

                ch = CHAPTER_RE.match(line)
                if ch:
                    flush()
                    current_chapter = int(ch.group(1))
                    continue

                m_only = HS_ONLY_RE.match(line)
                m_text = HS_WITH_TEXT_RE.match(line)

                if m_only:
                    flush()
                    buffer = {"hs_code": m_only.group(1), "text": "", "page": page_no}
                    continue

                if m_text:
                    flush()
                    buffer = {
                        "hs_code": m_text.group(1),
                        "text": m_text.group(2),
                        "page": page_no
                    }
                    continue

                if buffer:
                    buffer["text"] += " " + line

    flush()
    return rows

# ----------------------------
# DB UPSERT
# ----------------------------


def upsert_rows(conn, rows, schedule_type):
    sql = """
        INSERT INTO itc_hs_master (
            hs_code,
            description,
            policy,
            schedule_type,
            chapter_num,
            metadata
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (hs_code, schedule_type)
        DO UPDATE SET
            description = EXCLUDED.description,
            policy = EXCLUDED.policy,
            metadata = EXCLUDED.metadata
    """

    with conn.cursor() as cur:
        for r in rows:
            cur.execute(
                sql,
                (
                    r["hs_code"],
                    r["description"],
                    r["policy"],
                    schedule_type,
                    r["chapter"],
                    Json({"page": r["page"]}),
                ),
            )


# ----------------------------
# Ingestion
# ----------------------------
def process_directory(path, schedule_type):
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False

    try:
        for fname in sorted(os.listdir(path)):
            if not fname.endswith(".pdf"):
                continue

            print(f"\n→ Parsing {fname} [{schedule_type}]")

            full_path = os.path.join(path, fname)
            try:
                rows = parse_itc_hs(full_path)
                print(f"  • Parsed rows: {len(rows)}")

                upsert_rows(conn, rows, schedule_type)
                mark_success(conn, fname, schedule_type)
                conn.commit()

                print(f"  ✓ Inserted into itc_hs_master ({schedule_type})")

            except Exception as e:
                conn.rollback()
                mark_failed(conn, fname, schedule_type, str(e))
                conn.commit()
                print(f"  ✗ Failed: {e}")

    finally:
        conn.close()

# ----------------------------
# CLI
# ----------------------------
if __name__ == "__main__":
    if os.path.exists("./data/HS_Codes/Import"):
        process_directory("./data/HS_Codes/Import", "import")

    if os.path.exists("./data/HS_Codes/Export"):
        process_directory("./data/HS_Codes/Export", "export")
