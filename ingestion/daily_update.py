"""Bring the database up to date with the DGFT website. Safe to run again: it only loads what changed.

  python daily_update.py --check      show what would change and write nothing
  python daily_update.py              update notices, policy chapters and the HS schedule

Needs DATABASE_URL, and Tesseract's English data in TESSDATA_DIR for scanned pages.
"""
import os
import re
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from datetime import date

import psycopg2
import pypdfium2

import dgft
import ingest_core_p0_p1_p2 as documents
import upload_hs_code_itc_hs_master as schedule

SINCE = date(2025, 4, 1)  # start of financial year 2025-26; older changes are already in the policy chapters
HS_FIELDS = ("description", "policy", "policy_conditions", "path", "notification", "notification_date")


# ---------- notices and policy chapters ----------

def read_document(document):
    """Return (document, pages, error). Runs in a worker process."""
    try:
        os.environ["OMP_THREAD_LIMIT"] = "1"
        pdf = pypdfium2.PdfDocument(dgft.download(document.info["url"]))
        pages = [(i + 1, *documents.read_page(pdf[i])) for i in range(len(pdf))]
        return document, pages, None
    except Exception as error:  # one broken file must not stop the others
        return document, [], f"{type(error).__name__}: {error}"


def find_new(found, loaded):
    """Return the documents whose address is not the stored one. DGFT gives a corrected file a new address."""
    # The site lists a few notices twice. Keep the upper (newer) one, or they would replace each other on every run.
    found = {d.info["file"]: d for d in reversed(found)}.values()
    return [d for d in found if loaded.get(d.info["file"]) != d.info["url"]]


def update_documents(conn, site, check):
    with conn, conn.cursor() as cur:
        cur.execute("SELECT DISTINCT metadata->>'file', metadata->>'url' FROM knowledge_base")
        loaded = dict(cur.fetchall())
    todo = find_new(site.documents(SINCE), loaded)
    print(f"Documents: {len(todo)} new or changed")
    if check or not todo:
        for d in todo:
            print("  ", d.issued or "", d.info["title"][:120])
        return []

    failed, model = [], None
    # Four, so that a computer in use stays responsive.
    with ProcessPoolExecutor(4) as pool:
        for document, pages, error in pool.map(read_document, todo):
            passages = documents.make_passages(document.level, document.issued, document.info, pages)
            if error or not passages:
                failed.append(f"{document.info['title'][:80]}: {error or 'no text found'}")
                continue
            model = model or load_model()
            documents.save(conn, model, passages)
            print(f"{len(passages):5} passages | {document.info['title'][:110]}", flush=True)

    if not any(d.level == "p0" for d in todo) or any("Chapter" in f for f in failed):
        return failed
    # The current chapters are in, so drop the copies loaded from data/, which have no address.
    with conn, conn.cursor() as cur:
        cur.execute("""
            DELETE FROM knowledge_base WHERE doc_level = 'p0' AND metadata->>'url' IS NULL
              AND (metadata->>'title' LIKE 'Foreign Trade Policy 2023%%'
                   OR metadata->>'title' = 'Handbook of Procedures 2023')
        """)
        print(f"Removed {cur.rowcount} passages of older policy chapters")
    return failed


def load_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer("all-MiniLM-L6-v2", device=os.getenv("EMBED_DEVICE", "cpu"))


# ---------- HS schedule ----------

def chapter_rows(kind, chapter, data):
    """Turn one chapter from the site into rows for itc_hs_master."""
    prefix = f"{chapter:02d}"
    items = {}
    for entry in data.get("itcCodeClassifications") or []:
        code = re.sub(r"[\s.]", "", entry["itcCode"] or "")
        # The site puts the export policy in the "imp" fields too.
        if re.fullmatch(r"\d{4}|\d{6}|\d{8}", code) and code.startswith(prefix):
            if code not in items or entry["impPolicy"]:
                items[code] = entry
    conditions = [
        f"{int(note['noteSerialNo'])}. {dgft.clean(note['notes'])}"
        for group in data.get("notes") or [] if group["noteName"] == "Policy Condition"
        for note in group["noteDetails"] or [] if (note["noteSerialNo"] or "").isdigit()
    ]
    title = dgft.clean(data["chapterDesc"])
    rows = [{
        "hs_code": prefix, "description": title, "policy": None,
        "policy_conditions": "\n".join(conditions) or None, "schedule_type": kind,
        "chapter_num": chapter, "hs_level": 2, "parent_hs_code": None, "metadata": {"path": title},
    }]
    for code, entry in sorted(items.items()):
        parents = [code[:n] for n in (4, 6) if n < len(code) and code[:n] in items]
        # "Other" means nothing alone, so keep the wording of the headings above it.
        path = " > ".join(dict.fromkeys(dgft.clean(items[c]["itcDescription"]) for c in [*parents, code]))
        rows.append({
            "hs_code": code, "description": dgft.clean(entry["itcDescription"]),
            "policy": schedule.clean_policy(dgft.clean(entry["impPolicy"])),
            "policy_conditions": schedule.clean_condition(dgft.clean(entry["impCondition"])),
            "schedule_type": kind, "chapter_num": chapter, "hs_level": len(code),
            "parent_hs_code": parents[-1] if parents else prefix,
            "metadata": {
                "path": path, "notification": dgft.clean(entry["notificationNo"]),
                "notification_date": dgft.clean(entry["notificationDate"]),
            },
        })
    return rows


def compare(rows, stored):
    """Return (rows to save, keys to delete, eight-digit policy changes)."""
    changed, policy_changes = [], []
    for row in rows:
        key = (row["schedule_type"], row["hs_code"])
        values = {**row, **row["metadata"]}
        new = tuple(values.get(f) or "" for f in HS_FIELDS)
        old = stored.get(key)
        if new != old:
            changed.append(row)
            if old and row["hs_level"] == 8 and new[1] != old[1]:
                policy_changes.append((*key, old[1], new[1]))
    return changed, sorted(set(stored) - {(r["schedule_type"], r["hs_code"]) for r in rows}), policy_changes


def update_schedule(conn, site, check):
    rows = []
    for kind, chapter, data in site.schedule():
        found = chapter_rows(kind, chapter, data)
        if len(found) < 2:
            raise RuntimeError(f"The site returned no goods for {kind} chapter {chapter}. Nothing was changed.")
        rows += found

    with conn, conn.cursor() as cur:
        cur.execute("""
            SELECT schedule_type, hs_code, coalesce(description, ''), coalesce(policy, ''),
                   coalesce(policy_conditions, ''), coalesce(metadata->>'path', ''),
                   coalesce(metadata->>'notification', ''), coalesce(metadata->>'notification_date', '')
            FROM itc_hs_master
        """)
        stored = {tuple(r[:2]): tuple(r[2:]) for r in cur.fetchall()}
    changed, gone, policy_changes = compare(rows, stored)
    print(f"HS schedule: {len(rows)} rows on the site, {len(changed)} new or changed, {len(gone)} removed")
    for kind, code, old, new in policy_changes:
        print(f"  {kind} {code}: {old or 'blank'} -> {new or 'blank'}")
    if len(gone) > len(stored) * 0.05:
        raise RuntimeError("Over 5% of the codes are missing from the site. Nothing was changed.")
    if check:
        return
    if changed:
        schedule.save(changed)
    if gone:
        with conn, conn.cursor() as cur:
            cur.execute("DELETE FROM itc_hs_master WHERE (schedule_type, hs_code) IN %s", (tuple(gone),))


def main(check=False):
    from dotenv import load_dotenv

    load_dotenv()
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    site = dgft.Dgft()
    # The schedule goes first: a wrong import policy misleads users more than a missing notice.
    failed = []
    try:
        update_schedule(conn, site, check)
    except Exception as error:  # a problem with the schedule must not hold back the notices
        traceback.print_exc()
        failed.append(f"HS schedule: {type(error).__name__}: {error}")
    failed += update_documents(conn, site, check)
    if failed:
        # Only now, so that one bad file does not hold back the rest. They are tried again on the next run.
        raise RuntimeError("Could not load:\n" + "\n".join(failed))


if __name__ == "__main__":
    main(check="--check" in sys.argv)
