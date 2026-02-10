import os
import json
import psycopg2
from dotenv import load_dotenv
from docling.document_converter import DocumentConverter
from sentence_transformers import SentenceTransformer

load_dotenv()

# --- CONFIGURATION ---
# Use the "Connection Pooler" URI from Supabase Settings > Database
# Mode: Session, Port: 5432 (or 6543)
#DB_CONNECTION = "postgresql://postgres.[PROJ-ID]:[PASS]@aws-0-[REGION].pooler.supabase.com:5432/postgres?sslmode=require"

# Fetch variables
USER = os.getenv("user")
PASSWORD = os.getenv("password")
HOST = os.getenv("host")
PORT = os.getenv("port")
DBNAME = os.getenv("dbname")

# --- TOOLS ---
converter = DocumentConverter()
model = SentenceTransformer("all-MiniLM-L6-v2")  # 384 dimensions


def ingest_pdfs(directory):
    # conn = psycopg2.connect(DB_CONNECTION)
    conn = psycopg2.connect(
        user=USER, password=PASSWORD, host=HOST, port=PORT, dbname=DBNAME
    )
    cur = conn.cursor()

    for filename in os.listdir(directory):
        if filename.endswith(".pdf"):
            print(f"📄 Processing: {filename}")

            # 1. Local PDF to Markdown (Superior Table Handling)
            result = converter.convert(os.path.join(directory, filename))
            markdown = result.document.export_to_markdown()

            # 2. Basic Chunking (By paragraph)
            chunks = [c for c in markdown.split("\n\n") if len(c) > 50]

            for chunk in chunks:
                # 3. Generate Local Embedding
                vector = model.encode(chunk).tolist()

                metadata_json = json.dumps({"source": filename, "type": "baseline"})

                # 4. Upload to Cloud Supabase
                cur.execute(
                    "INSERT INTO knowledge_base (content, metadata, embedding) VALUES (%s, %s, %s)",
                    (chunk, metadata_json, vector),
                )

            conn.commit()
            print(f"✅ Finished {filename}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    ingest_pdfs("./baseline_data")
