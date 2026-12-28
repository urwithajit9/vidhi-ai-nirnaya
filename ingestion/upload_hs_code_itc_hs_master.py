"""Load the ITC(HS) import and export schedule PDFs into itc_hs_master, with embeddings.

  python upload_hs_code_itc_hs_master.py --check   parse only and print a quality report
  python upload_hs_code_itc_hs_master.py           parse, embed and upsert
"""
import collections
import glob
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pdfplumber

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

COLUMNS = ("code", "description", "policy", "condition", "notification", "date")
CHAPTER_RE = re.compile(r"^Chapter\s+(\d{1,2})\s+(.+)", re.MULTILINE)
POLICY_WORD_RE = re.compile(r"free|restricted|prohibited|ste\b|state trading", re.IGNORECASE)


def clean(text):
    return " ".join((text or "").split())


def clean_policy(text):
    # Narrow columns split words, for example "Restric ted".
    word = re.sub(r"[\s*]", "", text).capitalize()
    return word if word in ("Free", "Restricted", "Prohibited") else clean(text) or None


def clean_condition(text):
    # The PDFs' font turns the rupee sign into "?".
    return re.sub(r"\?\s?(?=\d)", "₹", clean(text)).strip("- ") or None


def find_import_columns(page):
    """Return the left edge of each column if this page has the import table header."""
    for table in page.find_tables():
        for row in table.rows:
            words = page.crop(row.bbox).extract_words()
            texts = [w["text"] for w in words]
            if not {"HS", "Code", "Description", "Condition", "Date"} <= set(texts):
                continue
            left = lambda name: min(w["x0"] for w in words if w["text"] == name)
            condition = max(w["x0"] for w in words if w["text"] == "Policy" and w["x0"] < left("Condition"))
            policy = min(
                w["x0"] for w in words
                if w["text"] in ("Import", "Policy") and left("Description") < w["x0"]
            )
            edges = [left("HS"), left("Description"), policy, condition, left("No."), left("Date")]
            return [edge - 3 for edge in edges]
    return None


def import_rows(pdf):
    """The import tables only have horizontal rules, so words are split by column position."""
    edges = None
    for number, page in enumerate(pdf.pages, 1):
        edges = find_import_columns(page) or edges
        if not edges:
            continue
        for table in page.find_tables():
            if len(table.rows[0].cells) != 1:
                continue  # notes and conditions, not products
            for row in table.rows:
                cells = [[] for _ in COLUMNS]
                for word in page.crop(row.bbox).extract_words():
                    if set(word["text"]) <= {"-"} and word["x0"] < edges[1]:
                        continue  # indent dashes between code and description
                    cells[max(0, sum(word["x0"] >= e for e in edges) - 1)].append(word["text"])
                yield number, [" ".join(c) for c in cells]


def export_rows(pdf):
    in_products = False
    for number, page in enumerate(pdf.pages, 1):
        for table in page.extract_tables():
            for row in table:
                cells = [clean(c) for c in row]
                if "code" in cells[0].lower():
                    in_products = True
                elif cells[0].lower() in ("sl.no.", "main notes", "policy conditions", "policy condition"):
                    in_products = False
                elif in_products:
                    yield number, (cells + [""] * len(COLUMNS))[: len(COLUMNS)]


def chapter_conditions(pdf):
    """Text of the numbered 'Policy Condition' notes that products refer to."""
    found, inside = [], False
    for page in pdf.pages:
        for table in page.extract_tables():
            if len(table[0]) < 3:
                continue
            for row in table:
                first, rest = clean(row[0]), clean(row[1])
                if first.lower().startswith("policy condition"):
                    inside = True
                elif re.search(r"notes$|code", first.lower()):
                    inside = False
                elif inside and first.lower() != "sl.no.":
                    if first:
                        found.append(f"{first}. {rest}")
                    elif found:
                        found[-1] += f" {rest}"
    return "\n".join(found)


def parse_schedule(path, schedule_type):
    """Return (rows, rejected codes) for one chapter PDF named <chapter>.pdf."""
    chapter = int(os.path.splitext(os.path.basename(path))[0])
    prefix = f"{chapter:02d}"
    items, rejected, current = {}, [], None

    with pdfplumber.open(path) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        title = next((clean(t) for n, t in CHAPTER_RE.findall(text) if int(n) == chapter), "")
        reader = import_rows if schedule_type == "import" else export_rows
        for page, cells in reader(pdf):
            code = re.sub(r"[\s.]", "", cells[0])
            if re.fullmatch(r"\d{4}|\d{6}|\d{8}", code):
                if not code.startswith(prefix):
                    rejected.append(code)
                    current = None
                    continue
                current = {"page": page, **dict(zip(COLUMNS, cells)), "code": code}
                # A repeated code keeps the row that has a policy.
                if code not in items or current["policy"]:
                    items[code] = current
            elif current and not code:
                # The row continues from the previous page.
                for name, value in zip(COLUMNS[1:], cells[1:]):
                    current[name] = clean(f"{current[name]} {value}")
        conditions = chapter_conditions(pdf)

    rows = [{
        "hs_code": prefix, "description": title, "policy": None,
        "policy_conditions": conditions or None, "schedule_type": schedule_type,
        "chapter_num": chapter, "hs_level": 2, "parent_hs_code": None,
        "metadata": {"path": title},
    }]
    for code, item in sorted(items.items()):
        parents = [code[:n] for n in (4, 6) if n < len(code) and code[:n] in items]
        # "Other" means nothing alone, so keep the wording of the headings above it.
        path = " > ".join(dict.fromkeys(items[c]["description"] for c in [*parents, code]))
        rows.append({
            "hs_code": code, "description": item["description"],
            "policy": clean_policy(item["policy"]), "policy_conditions": clean_condition(item["condition"]),
            "schedule_type": schedule_type, "chapter_num": chapter, "hs_level": len(code),
            "parent_hs_code": parents[-1] if parents else prefix,
            "metadata": {
                "path": path, "page": item["page"],
                "notification": item["notification"], "notification_date": item["date"],
            },
        })
    return rows, rejected


def _parse(args):
    return args, *parse_schedule(*args)


def parse_all():
    jobs = [
        (path, kind)
        for kind in ("import", "export")
        for path in sorted(glob.glob(f"{DATA_DIR}/hs_codes/{kind}/[0-9]*.pdf"))
    ]
    with ProcessPoolExecutor() as pool:
        return list(pool.map(_parse, jobs))


def report(results):
    for kind in ("import", "export"):
        rows = [r for (_, k), rs, _ in results if k == kind for r in rs]
        full = [r for r in rows if r["hs_level"] == 8]
        policies = collections.Counter(r["policy"] for r in full)
        print(f"{kind}: {len(rows)} rows, {len(full)} eight-digit codes, "
              f"{sum(bool(r['policy_conditions']) for r in full)} with a condition, "
              f"{sum(not r['policy'] for r in full)} without a policy, "
              f"{sum(not r['description'] for r in rows)} without a description")
        print("  policies:", policies.most_common(12))
        print("  unusual policies:", [
            (r["hs_code"], r["policy"][:60]) for r in full
            if r["policy"] and not POLICY_WORD_RE.search(r["policy"])][:10])
        print("  no policy:", [(r["hs_code"], r["metadata"]["path"][-60:]) for r in full if not r["policy"]][:8])
        print("  files without products:", [p for (p, k), rs, _ in results if k == kind and len(rs) < 2])
        print("  rejected codes:", [(os.path.basename(p), bad[:4]) for (p, k), _, bad in results if k == kind and bad])


def embedding_text(path):
    """Put the product's own wording first and shorten the headings, which can be very long."""
    parts = [re.sub(r"-{2,}|:\s*$", "", part).strip()[:120] for part in path.split(" > ")]
    return ". ".join(reversed(parts))


def save(rows):
    import psycopg2
    from dotenv import load_dotenv
    from psycopg2.extras import Json, execute_values
    from sentence_transformers import SentenceTransformer

    load_dotenv()
    model = SentenceTransformer("all-MiniLM-L6-v2", device=os.getenv("EMBED_DEVICE", "cpu"))
    vectors = model.encode([embedding_text(r["metadata"]["path"]) for r in rows], batch_size=128, show_progress_bar=True)

    fields = ("hs_code", "description", "policy", "policy_conditions", "schedule_type",
              "chapter_num", "hs_level", "parent_hs_code", "metadata")
    values = [
        tuple(Json(r[f]) if f == "metadata" else r[f] for f in fields) + (str(v.tolist()),)
        for r, v in zip(rows, vectors)
    ]
    updates = ", ".join(f"{f} = EXCLUDED.{f}" for f in (*fields, "embedding")
                        if f not in ("hs_code", "schedule_type"))
    with psycopg2.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        execute_values(cur, f"""
            INSERT INTO itc_hs_master ({", ".join(fields)}, embedding) VALUES %s
            ON CONFLICT (hs_code, schedule_type) DO UPDATE SET {updates}, updated_at = now()
        """, values, page_size=500)
        cur.execute("SELECT count(*) FROM itc_hs_master")
        total = cur.fetchone()[0]
    print(f"Saved {len(rows)} rows. The table holds {total}"
          + (", so it still has codes from an earlier load that are not in these PDFs." if total > len(rows) else "."))


if __name__ == "__main__":
    parsed = parse_all()
    report(parsed)
    if "--check" not in sys.argv:
        save([row for _, rows, _ in parsed for row in rows])
