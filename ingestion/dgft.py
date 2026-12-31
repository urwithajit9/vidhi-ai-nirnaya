"""Reads notices, policy chapters and the ITC(HS) schedule from the DGFT website. No browser is needed."""
import html
import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from html.parser import HTMLParser

import requests

SITE = "https://www.dgft.gov.in/CP/"
FILES = "https://content.dgft.gov.in/"
CHAPTERS = [n for n in range(1, 99) if n != 77]  # chapter 77 is reserved and has no goods

# page: (folder, doc_level, doc_type, label)
NOTICES = {
    "notification": ("notifications", "p1", "notification", "Notification"),
    "circular": ("circulars", "p2", "circular", "Policy Circular"),
    "public-notice": ("public_notices", "p2_pn", "public_notice", "Public Notice"),
}
POLICY_BOOKS = {
    "ft-policy": ("FTP", "Foreign Trade Policy 2023"),
    "ft-procedures": ("HBP", "Handbook of Procedures 2023"),
}


@dataclass(frozen=True)
class Document:
    level: str
    issued: date | None
    info: dict  # the metadata saved with every passage


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    # The site holds stray "Â" characters left by a wrong text encoding, and zero-width spaces.
    return " ".join(re.sub("[\u00c2\u200b\ufeff]", " ", text).split())


class TableParser(HTMLParser):
    """Collects each table row as a list of [text, link] cells."""

    def __init__(self):
        super().__init__()
        self.rows, self.cell = [], None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag == "td" and self.rows:
            self.cell = ["", None]
            self.rows[-1].append(self.cell)
        elif tag == "a" and self.cell is not None:
            self.cell[1] = dict(attrs).get("href") or self.cell[1]

    def handle_endtag(self, tag):
        if tag == "td":
            self.cell = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell[0] += data


def read_table(page_html, columns):
    parser = TableParser()
    parser.feed(page_html)
    return [[(clean(text), link) for text, link in row] for row in parser.rows if len(row) == columns]


def notice_name(number, issued):
    """Return '57/2025-26' for a plain number, or None for a corrigendum and similar."""
    plain = re.fullmatch(r"(?:Public Notice No\.?\s*)?(\d+)\s*(?:/\s*(\d{4})(?:-\d{2,4})?)?", number)
    if not plain:
        return None
    # The financial year starts in April.
    year = int(plain[2]) if plain[2] else issued.year - (issued.month < 4)
    return f"{plain[1]}/{year}-{(year + 1) % 100:02d}"


def parse_notices(page, page_html):
    folder, level, doc_type, label = NOTICES[page]
    for _, number, _, subject, day, _, attachment in read_table(page_html, 7):
        number, subject = number[0], re.sub(r"[\s\-–—]*\breg(?:arding)?\.?$", "", subject[0])
        issued = datetime.strptime(day[0], "%d/%m/%Y").date()
        name = notice_name(number, issued)
        heading = f"DGFT {label} No. {name}" if name else f"DGFT {number or label}"
        # Same file names as the PDFs in data/, so a notice loaded from there is replaced and not repeated.
        file = f"{folder}/{number.replace('/', '-')}_{issued}.pdf".replace(" ", "_")
        yield Document(level, issued, {
            "doc_type": doc_type, "file": file, "number": name or number, "date": issued.isoformat(),
            "title": f"{heading}: {subject[:200]}", "url": attachment[1],
        })


def parse_policy_book(page, page_html):
    code, title = POLICY_BOOKS[page]
    for _, name, attachment in read_table(page_html, 3):
        chapter = int(re.search(r"CHAPTER\s+(\d+)", name[0], re.IGNORECASE)[1])
        yield Document("p0", None, {
            "doc_type": "law", "file": f"core/{code}_Chapter_{chapter:02d}.pdf",
            "title": f"{title}, Chapter {chapter}", "url": attachment[1],
        })


class Dgft:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "Mozilla/5.0 (compatible; trade-policy-updater)"

    def page(self, name):
        response = self.session.get(SITE, params={"opt": name}, timeout=60)
        response.raise_for_status()
        return response.text

    def documents(self, since):
        """Every notice issued on or after `since`, and the current policy chapters."""
        found = []
        for page in NOTICES:
            notices = list(parse_notices(page, self.page(page)))
            if not notices:
                raise RuntimeError(f"No rows on the DGFT {page} page. Its layout may have changed.")
            found += [d for d in notices if d.issued >= since]
        for page in POLICY_BOOKS:
            chapters = list(parse_policy_book(page, self.page(page)))
            if len(chapters) < 11:
                raise RuntimeError(f"Only {len(chapters)} chapters on the DGFT {page} page.")
            found += chapters
        return [d for d in found if d.info["url"]]

    def chapter(self, token, code, chapter, wait=10):
        """Return one chapter. The site sometimes sends broken JSON or an error, so try three times."""
        for attempt in range(1, 4):
            try:
                response = self.session.post(
                    f"{SITE}webHP?requestType=ApplicationRH&screenId=90000802&actionVal=getChapterDetails",
                    data={"itcCode": f"{chapter:02d}", "expType": code},
                    headers={"X-CSRF-TOKEN": token}, timeout=60,
                )
                response.raise_for_status()
                return response.json()
            except requests.RequestException as error:  # includes broken JSON
                if attempt == 3:
                    raise
                print(f"Chapter {chapter}, try {attempt}: {type(error).__name__}", flush=True)
                time.sleep(wait * attempt)

    def schedule(self, pause=0.1):
        """Yield (schedule type, chapter number, data) for the whole ITC(HS) schedule."""
        token = re.search(r'name=["\']_csrf["\'] content=["\']([^"\']+)', self.page("itchs-import-export"))
        for kind, code in (("import", "1"), ("export", "2")):
            for chapter in CHAPTERS:
                yield kind, chapter, self.chapter(token[1], code, chapter)
                time.sleep(pause)


def download(url):
    if not url.startswith(FILES):
        raise ValueError(f"Not an official DGFT file address: {url[:100]}")
    response = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    if not response.content.startswith(b"%PDF"):
        raise ValueError("The file is not a PDF")
    return response.content
