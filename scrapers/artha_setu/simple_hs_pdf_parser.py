import re
import sys
import json
import pdfplumber

# ----------------------------
# Regex
# ----------------------------
CHAPTER_RE = re.compile(r"^Chapter\s+(\d{2})\s+(.*)", re.IGNORECASE)
HS_ONLY_RE = re.compile(r"^(\d{4}|\d{6}|\d{8})$")
HS_WITH_TEXT_RE = re.compile(r"^(\d{4}|\d{6}|\d{8})\s+(.*)")
POLICY_RE = re.compile(r"\b(Restricted|Free|Prohibited|STE)\b", re.IGNORECASE)


def clean(text):
    return " ".join(text.split()).strip() if text else ""


def detect_policy(text):
    m = POLICY_RE.search(text)
    return m.group(1).capitalize() if m else ""


def parse_itc_hs(pdf_path):
    tree = {}

    current_chapter = None
    current_4 = None
    current_6 = None
    buffer = None

    def flush_buffer():
        nonlocal buffer, current_4, current_6

        if not buffer:
            return

        code = buffer["hs_code"]
        level = len(code)

        # Cannot attach without a 4-digit context
        if level > 4 and not current_4:
            buffer = None
            return

        policy = detect_policy(buffer["text"])

        node = {
            "hs_code": code,
            "description": clean(buffer["text"].replace(policy, "")),
            "policy": policy,
            "page": buffer["page"],
            "children": {}
        }

        if level == 4:
            tree[current_chapter]["headings"][code] = node
            current_4 = code
            current_6 = None

        elif level == 6:
            tree[current_chapter]["headings"][current_4]["children"][code] = node
            current_6 = code

        elif level == 8:
            if current_6:
                tree[current_chapter]["headings"][current_4]["children"][current_6]["children"][code] = node
            else:
                tree[current_chapter]["headings"][current_4]["children"][code] = node

        buffer = None

    # ----------------------------
    # PDF scan
    # ----------------------------
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, 1):
            text = page.extract_text()
            if not text:
                continue

            for raw_line in text.split("\n"):
                line = clean(raw_line)
                if not line:
                    continue

                # ---- Chapter ----
                ch = CHAPTER_RE.match(line)
                if ch:
                    flush_buffer()
                    chap_no, chap_title = ch.group(1), ch.group(2)
                    tree[chap_no] = {
                        "chapter": chap_no,
                        "title": chap_title,
                        "headings": {}
                    }
                    current_chapter = chap_no
                    current_4 = current_6 = None
                    continue

                # ---- HS code ONLY ----
                m_only = HS_ONLY_RE.match(line)
                if m_only:
                    flush_buffer()
                    buffer = {
                        "hs_code": m_only.group(1),
                        "text": "",
                        "page": page_num
                    }
                    continue

                # ---- HS code + text ----
                m = HS_WITH_TEXT_RE.match(line)
                if m:
                    flush_buffer()
                    buffer = {
                        "hs_code": m.group(1),
                        "text": m.group(2),
                        "page": page_num
                    }
                    continue

                # ---- Continuation ----
                if buffer:
                    buffer["text"] += " " + line

    flush_buffer()
    return tree


# ----------------------------
# CLI
# ----------------------------
def main():
    if len(sys.argv) < 2:
        print("Usage: python simple_hs_pdf_parser.py <pdf>")
        sys.exit(1)

    pdf_path = sys.argv[1]
    data = parse_itc_hs(pdf_path)
    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
