import os
import json
import psycopg2
import pdfplumber
import re
from dotenv import load_dotenv

load_dotenv()

# Database credentials
DB_CONFIG = {
    "user": os.getenv("user"),
    "password": os.getenv("password"),
    "host": os.getenv("host"),
    "port": os.getenv("port"),
    "dbname": os.getenv("dbname"),
}


def is_valid_hs_code(code_str):
    """Check if a string looks like a valid HS code (4, 6, or 8 digits)"""
    if not code_str:
        return False

    # Remove any whitespace and newlines
    clean_code = code_str.strip().replace(" ", "").replace("\n", "")

    # Check if it's numeric and has valid length
    if not clean_code.isdigit():
        return False

    return len(clean_code) in [4, 6, 8]


def clean_text(text):
    """Clean text by removing extra whitespace and newlines"""
    if not text:
        return ""
    return " ".join(text.split())


def sync_export_policy(directory, schedule_type="export"):
    """
    Parse ITC(HS) export policy PDFs and sync to database

    Args:
        directory: Path to folder containing PDF files
        schedule_type: 'import' or 'export'
    """
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    total_inserted = 0
    total_skipped = 0

    # Get list of PDF files
    pdf_files = sorted([f for f in os.listdir(directory) if f.endswith(".pdf")])

    print(f"\n{'='*60}")
    print(f"Starting {schedule_type.upper()} policy sync")
    print(f"Found {len(pdf_files)} PDF files")
    print(f"{'='*60}\n")

    for filename in pdf_files:
        file_path = os.path.join(directory, filename)
        print(f"\n📄 Processing: {filename}")

        file_inserted = 0
        file_skipped = 0

        try:
            with pdfplumber.open(file_path) as pdf:
                # Flags to track parsing state
                data_started = False
                current_chapter = None

                for page_num, page in enumerate(pdf.pages, 1):
                    # Extract chapter number from filename if possible
                    chapter_match = re.search(r"(\d+)\.pdf", filename)
                    if chapter_match:
                        current_chapter = int(chapter_match.group(1))

                    # Extract table with better settings for multiline cells
                    table = page.extract_table(
                        {
                            "vertical_strategy": "lines",
                            "horizontal_strategy": "lines",
                            "join_tolerance": 5,
                            "snap_tolerance": 3,
                        }
                    )

                    if not table:
                        continue

                    for row_idx, row in enumerate(table):
                        if not row or len(row) < 3:
                            continue

                        # Convert row to string for header detection
                        row_str = " ".join([str(c) if c else "" for c in row])

                        # Detect table header - this marks the start of data
                        if any(
                            header in row_str
                            for header in [
                                "Itc(hs) Code",
                                "ITC(HS) Code",
                                "Product Description",
                                "Export Policy",
                            ]
                        ):
                            data_started = True
                            continue

                        # Skip rows before the table starts
                        if not data_started:
                            continue

                        # Skip header-like rows
                        if "Main Notes" in row_str or "Policy Condition" in row_str:
                            if "Itc(hs) Code" not in row_str:
                                continue

                        # Extract and validate HS code (first column)
                        hs_code_raw = str(row[0]) if row[0] else ""
                        hs_code = clean_text(hs_code_raw)

                        # Skip if not a valid HS code
                        if not is_valid_hs_code(hs_code):
                            continue

                        # Extract other fields
                        description = (
                            clean_text(row[1]) if len(row) > 1 and row[1] else ""
                        )
                        policy = clean_text(row[2]) if len(row) > 2 and row[2] else ""
                        conditions = (
                            clean_text(row[3]) if len(row) > 3 and row[3] else ""
                        )

                        # Determine chapter from HS code if not already set
                        if not current_chapter and len(hs_code) >= 2:
                            current_chapter = int(hs_code[:2])

                        # Prepare metadata
                        metadata = {
                            "source_file": filename,
                            "page_number": page_num,
                            "extracted_date": "2025-02-09",
                        }

                        # Insert into database
                        try:
                            sql = """
                                INSERT INTO itc_hs_master (
                                    hs_code,
                                    description,
                                    import_policy,
                                    policy_conditions,
                                    schedule_type,
                                    chapter_num,
                                    metadata
                                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (hs_code, schedule_type)
                                DO UPDATE SET
                                    description = EXCLUDED.description,
                                    import_policy = EXCLUDED.import_policy,
                                    policy_conditions = EXCLUDED.policy_conditions,
                                    chapter_num = EXCLUDED.chapter_num,
                                    metadata = EXCLUDED.metadata;
                            """

                            cur.execute(
                                sql,
                                (
                                    hs_code,
                                    description,
                                    policy,
                                    conditions,
                                    schedule_type,
                                    current_chapter,
                                    json.dumps(metadata),
                                ),
                            )

                            file_inserted += 1

                        except Exception as e:
                            print(f"   ⚠️  Error inserting {hs_code}: {str(e)[:100]}")
                            file_skipped += 1

                # Commit after each file
                conn.commit()

        except Exception as e:
            print(f"   ❌ Error processing {filename}: {e}")
            conn.rollback()
            continue

        # Print file summary
        print(f"   ✓ Inserted: {file_inserted} | Skipped: {file_skipped}")
        total_inserted += file_inserted
        total_skipped += file_skipped

    # Close database connection
    cur.close()
    conn.close()

    # Print final summary
    print(f"\n{'='*60}")
    print(f"SYNC COMPLETE")
    print(f"{'='*60}")
    print(f"Total inserted/updated: {total_inserted}")
    print(f"Total skipped: {total_skipped}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    # Update this path to your export policy PDFs
    export_directory = "./data/HS_Codes/Export"

    # Run the sync
    sync_export_policy(export_directory, schedule_type="export")
