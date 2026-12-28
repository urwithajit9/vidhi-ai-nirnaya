import os
import time
import psycopg2
from dotenv import load_dotenv
from tabulate import tabulate

load_dotenv()

def monitor():
    conn = psycopg2.connect(
        user=os.getenv("user"),
        password=os.getenv("password"),
        host=os.getenv("host"),
        port=os.getenv("port"),
        dbname=os.getenv("dbname")
    )

    while True:
        try:
            cur = conn.cursor()
            os.system('clear' if os.name == 'nt' else 'clear')
            print(f"🕒 Last Update: {time.strftime('%Y-%m-%d %H:%M:%S')}")
            print("-" * 50)

            # 1. Knowledge Base Growth
            cur.execute("SELECT doc_level, count(*) FROM knowledge_base GROUP BY doc_level ORDER BY doc_level;")
            kb_stats = cur.fetchall()

            # 2. Latest Processed Files from Log
            cur.execute("""
                SELECT filename, schedule_type, status, parsed_at
                FROM hs_pdf_parse_log
                ORDER BY parsed_at DESC NULLS LAST LIMIT 5;
            """)
            log_stats = cur.fetchall()

            print("\n📈 KNOWLEDGE BASE PROGRESS (Chunks)")
            print(tabulate(kb_stats, headers=["Level", "Total Chunks"], tablefmt="grid"))

            print("\n📄 LATEST LOG ENTRIES")
            print(tabulate(log_stats, headers=["File", "Type/Key", "Status", "Timestamp"], tablefmt="grid"))

            print("\n(Ctrl+C to stop monitoring)")
            cur.close()
            time.sleep(30)

        except KeyboardInterrupt:
            print("\nStopping monitor...")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(5)

if __name__ == "__main__":
    monitor()