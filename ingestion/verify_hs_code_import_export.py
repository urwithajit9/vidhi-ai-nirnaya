import os
import psycopg2
from dotenv import load_dotenv
from tabulate import tabulate # pip install tabulate

load_dotenv()

def verify_hs_master():
    # 1. Database Connection
    try:
        conn = psycopg2.connect(
            user=os.getenv("user"),
            password=os.getenv("password"),
            host=os.getenv("host"),
            port=os.getenv("port"),
            dbname=os.getenv("dbname")
        )
        cur = conn.cursor()
        print("✅ Connection to Supabase successful.\n")
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        return

    # 2. Define Verification Queries
    queries = {
        "Total Row Count": "SELECT count(*) FROM itc_hs_master;",
        "Unique HS Codes": "SELECT count(DISTINCT hs_code) FROM itc_hs_master;",
        "Schedule Distribution": "SELECT schedule_type, count(*) FROM itc_hs_master GROUP BY schedule_type;",
        "Empty Descriptions": "SELECT count(*) FROM itc_hs_master WHERE description IS NULL OR description = '';",
        "Policy Coverage": "SELECT count(*) FROM itc_hs_master WHERE policy IS NOT NULL AND policy != '';"
    }

    print("📊 --- HS MASTER STATS ---")
    results = []
    for description, sql in queries.items():
        cur.execute(sql)
        res = cur.fetchall()
        # Handle different return shapes
        if len(res) == 1 and len(res[0]) == 1:
            results.append([description, res[0][0]])
        else:
            # For Group By results
            for row in res:
                results.append([f"{description} ({row[0]})", row[1]])

    print(tabulate(results, headers=["Metric", "Value"], tablefmt="grid"))

    # 3. Hierarchy Check (Levels)
    print("\n🌳 --- HIERARCHY CHECK (Sample) ---")
    cur.execute("""
        SELECT hs_code, hs_level, parent_hs_code, substring(description, 1, 50)
        FROM itc_hs_master
        WHERE hs_level IS NOT NULL
        ORDER BY hs_code ASC
        LIMIT 10;
    """)
    hierarchy = cur.fetchall()
    print(tabulate(hierarchy, headers=["HS Code", "Level", "Parent", "Desc Snippet"], tablefmt="presto"))

    # 4. Final Recommendation
    total_rows = results[0][1]
    if total_rows > 10000:
        print("\n🟢 VERDICT: HS Master looks healthy. Ready for document ingestion.")
    elif total_rows > 0:
        print("\n🟡 VERDICT: Data exists but count seems low. Ensure all 98 chapters were parsed.")
    else:
        print("\n🔴 VERDICT: HS Master is EMPTY. Do not start Core ingestion yet.")

    cur.close()
    conn.close()

if __name__ == "__main__":
    verify_hs_master()