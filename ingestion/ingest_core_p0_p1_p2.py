"""Load laws, notifications, circulars and public notices into knowledge_base.

Every passage stores its title, number, date, file and page, so answers can cite it.
Loading a file again replaces its earlier passages.

  python ingest_core_p0_p1_p2.py --check          read and split only, no database
  python ingest_core_p0_p1_p2.py                  load every file
  python ingest_core_p0_p1_p2.py notifications    load the files whose path contains this text

Scanned pages need Tesseract's English data (eng.traineddata) in TESSDATA_DIR.
"""
import glob
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import pypdfium2

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# folder: (doc_level, doc_type, title)
FOLDERS = {
    "core": ("p0", "law", None),
    "notifications": ("p1", "notification", "DGFT Notification No. {}"),
    "circulars": ("p2", "circular", "DGFT Policy Circular No. {}"),
    "public_notices": ("p2_pn", "public_notice", "DGFT Public Notice No. {}"),
}
CORE_TITLES = {
    "Customs-Manual-2025": "Customs Manual 2025",
    "HBP_Full": "Handbook of Procedures 2023",
    "SCOMET_Regs_2026": "SCOMET Regulations, January 2026 (advisory booklet)",
}
MAX_CHARS = 900  # MiniLM reads about 256 tokens and ignores the rest
MIN_PAGE_CHARS = 80  # fewer than this means the page is probably a scan


def clean(text):
    return " ".join(text.split())


def describe(path):
    """Work out title, number and date. Notices are stored as <number>_<YYYY-MM-DD>.pdf."""
    relative = Path(path).relative_to(DATA_DIR)
    level, doc_type, template = FOLDERS[relative.parts[0]]
    stem = relative.stem
    info = {"doc_type": doc_type, "file": relative.as_posix()}
    issued = None

    if template:
        raw, day = stem.rsplit("_", 1)
        number = re.sub(r"-(\d{4}-\d{2})(?!\d).*", r"/\1", raw)
        issued = date.fromisoformat(day)
        info.update(title=template.format(number), number=number, date=issued.isoformat())
    elif chapter := re.search(r"chapter\s*0?(\d+)", stem, re.IGNORECASE):
        info["title"] = f"Foreign Trade Policy 2023, Chapter {chapter.group(1)}"
    else:
        info["title"] = CORE_TITLES.get(stem, stem)
    return level, issued, info


def read_page(page):
    """Return (text, was_scanned)."""
    text = page.get_textpage().get_text_range().replace("\r\n", "\n")
    if len(text.strip()) >= MIN_PAGE_CHARS:
        return text, False
    if not any(True for _ in page.get_objects(filter=[pypdfium2.raw.FPDF_PAGEOBJ_IMAGE])):
        return text, False  # a blank or nearly blank page

    import tesserocr
    image = page.render(scale=300 / 72).to_pil().convert("L")
    with tesserocr.PyTessBaseAPI(path=os.environ["TESSDATA_DIR"], psm=tesserocr.PSM.AUTO) as api:
        api.SetImage(image)
        return api.GetUTF8Text(), True


def split_text(text):
    """Join paragraphs into passages of up to MAX_CHARS, cutting long ones at sentences."""
    pieces = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = clean(paragraph)
        if len(paragraph) <= MAX_CHARS:
            pieces.append(paragraph)
            continue
        for sentence in re.split(r"(?<=[.;:])\s+", paragraph):
            pieces += [sentence[i:i + MAX_CHARS] for i in range(0, len(sentence), MAX_CHARS)]

    passages = [""]
    for piece in filter(None, pieces):
        if len(passages[-1]) + len(piece) + 1 > MAX_CHARS:
            passages.append("")
        passages[-1] = f"{passages[-1]}\n{piece}".strip()
    return [p for p in passages if len(p) >= 40]


def read_range(path, start, stop):
    pdf = pypdfium2.PdfDocument(path)
    return [(i + 1, *read_page(pdf[i])) for i in range(start, min(stop, len(pdf)))]


def build_passages(path, pages):
    level, issued, info = describe(path)
    full_text = "\n".join(text for _, text, _ in pages)
    if "number" in info:
        subject = re.search(
            r"\b(?:Subject\s*[:.\-–—]|Sub\s*[:.])[\s:.\-–—]*(.+?)(?:\s*[-–—]\s*reg(?:arding)?\b|\s*\breg\.|\n\s*\n|\Z)",
            full_text, re.DOTALL | re.IGNORECASE)
        if subject:
            info["title"] += f": {clean(subject.group(1))[:200]}"
    return make_passages(level, issued, info, pages)


def make_passages(level, issued, info, pages):
    return [
        (passage, level, issued, {**info, "page": number, "scanned": scanned})
        for number, text, scanned in pages
        for passage in split_text(text)
    ]


def read_documents(paths, pages_per_job=20):
    """Yield (path, passages) as each document finishes. Pages are read in parallel."""
    # One thread per process: Tesseract's own threads compete with each other.
    os.environ["OMP_THREAD_LIMIT"] = "1"
    collected, waiting = {p: [] for p in paths}, {}
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        jobs = {}
        for path in paths:
            starts = range(0, len(pypdfium2.PdfDocument(path)), pages_per_job)
            waiting[path] = len(starts)
            for start in starts:
                jobs[pool.submit(read_range, path, start, start + pages_per_job)] = path
        for job in as_completed(jobs):
            path = jobs[job]
            collected[path] += job.result()
            waiting[path] -= 1
            if not waiting[path]:
                yield path, build_passages(path, sorted(collected.pop(path)))


def save(conn, model, passages):
    from psycopg2.extras import Json, execute_values

    # The title gives each passage the context that its own text lacks.
    vectors = model.encode([f"{p[3]['title']}\n{p[0]}" for p in passages], batch_size=64)
    rows = [
        (content, level, issued, Json(info), str(vector.tolist()))
        for (content, level, issued, info), vector in zip(passages, vectors)
    ]
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM knowledge_base WHERE metadata->>'file' = %s", (passages[0][3]["file"],))
        execute_values(cur, """
            INSERT INTO knowledge_base (content, doc_level, effective_date, metadata, embedding) VALUES %s
        """, rows)


def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    check = "--check" in sys.argv
    paths = sorted(
        p for folder in FOLDERS for p in glob.glob(f"{DATA_DIR}/{folder}/**/*.pdf", recursive=True)
        if not args or any(a in os.path.relpath(p, DATA_DIR) for a in args)
    )

    if not check:
        import psycopg2
        from dotenv import load_dotenv
        from sentence_transformers import SentenceTransformer

        load_dotenv()
        conn = psycopg2.connect(os.environ["DATABASE_URL"])
        model = SentenceTransformer("all-MiniLM-L6-v2", device=os.getenv("EMBED_DEVICE", "cpu"))

    total, empty = 0, []
    for path, passages in read_documents(paths):
        if not passages:
            empty.append(path)
            continue
        if not check:
            save(conn, model, passages)
        total += len(passages)
        scanned = len({p[3]["page"] for p in passages if p[3]["scanned"]})
        print(f"{len(passages):5} passages, {scanned:3} scanned pages | {passages[0][3]['title']}", flush=True)

    print(f"{total} passages from {len(paths) - len(empty)} of {len(paths)} files.")
    if empty:
        sys.exit(f"No text found in: {empty}")


if __name__ == "__main__":
    main()
