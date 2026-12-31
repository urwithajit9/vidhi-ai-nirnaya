"""python -m unittest test_daily_update   (from the ingestion folder, no network or database)"""
import unittest
from datetime import date
from unittest.mock import Mock, patch

import requests

import daily_update
import dgft

ROW = (
    "<table><tr><th>Sl</th></tr><tr><td>1</td><td>{}</td><td>2025-26</td><td>Umbrellas – reg.</td><td>{}</td>"
    '<td>x</td><td><a href="https://content.dgft.gov.in/a b.pdf">Download</a></td></tr></table>'
)


def chapter(**entry):
    base = {"itcDescription": "Other", "impPolicy": "Free", "impCondition": "", "notificationNo": "", "notificationDate": ""}
    return {
        "chapterDesc": "Umbrellas", "notes": [
            {"noteName": "Main", "noteDetails": [{"noteSerialNo": "1", "notes": "Not a condition"}]},
            {"noteName": "Policy Condition", "noteDetails": [{"noteSerialNo": "05", "notes": "<p>Needs\n1. a licence</p>"}]},
        ],
        "itcCodeClassifications": [
            {**base, "itcCode": "6601", "itcDescription": "Umbrellas", "impPolicy": ""},
            {**base, "itcCode": "66019100", **entry},
            {**base, "itcCode": "85011000"},
        ],
    }


class DownloadTests(unittest.TestCase):
    def test_only_official_addresses_are_opened(self):
        for url in ("http://127.0.0.1/a.pdf", "https://content.dgft.gov.in.evil.example/a.pdf", "file:///etc/passwd"):
            with self.assertRaisesRegex(ValueError, "Not an official"):
                dgft.download(url)


class NoticeTests(unittest.TestCase):
    def test_number_formats(self):
        for shown, issued, expected in [
            ("57/2025-26", date(2026, 2, 5), "57/2025-26"),
            ("35 / 2025-26", date(2025, 9, 1), "35/2025-26"),
            ("54/2025-2026", date(2026, 3, 1), "54/2025-26"),
            ("47", date(2026, 11, 1), "47/2026-27"),
            ("10", date(2026, 2, 26), "10/2025-26"),
            ("Corrigendum to Notification No. 60/2025-26", date(2026, 2, 24), None),
        ]:
            self.assertEqual(dgft.notice_name(shown, issued), expected)

    def test_notice_row(self):
        notice, = dgft.parse_notices("notification", ROW.format("57/2025-26", "05/02/2026"))
        self.assertEqual(notice.info["title"], "DGFT Notification No. 57/2025-26: Umbrellas")
        self.assertEqual(notice.info["file"], "notifications/57-2025-26_2026-02-05.pdf")

    def test_find_new(self):
        newer, older = (dgft.Document("p1", None, {"file": "45.pdf", "url": url}) for url in ("newer", "older"))
        self.assertEqual(daily_update.find_new([newer, older], {"45.pdf": "older"}), [newer])
        self.assertEqual(daily_update.find_new([newer, older], {"45.pdf": "newer"}), [])


class BadReplyTests(unittest.TestCase):
    def site(self, *replies):
        site = dgft.Dgft()
        site.session = Mock()
        site.session.post.return_value.json.side_effect = replies
        return site

    def test_a_broken_reply_is_tried_again(self):
        broken = requests.exceptions.JSONDecodeError("Extra data", "{}{}", 2)
        self.assertEqual(self.site(broken, broken, {"ok": 1}).chapter("token", "1", 66, wait=0), {"ok": 1})
        with self.assertRaises(requests.exceptions.JSONDecodeError):
            self.site(broken, broken, broken).chapter("token", "1", 66, wait=0)

    @patch.dict("os.environ", DATABASE_URL="unused")
    @patch("daily_update.psycopg2.connect")
    @patch("daily_update.update_documents", return_value=[])
    @patch("daily_update.update_schedule", side_effect=RuntimeError("no goods"))
    def test_notices_load_when_the_schedule_fails(self, schedule, documents, connect):
        # The run must still fail, so that systemd tries again and sends the alert.
        with self.assertRaisesRegex(RuntimeError, "HS schedule: RuntimeError: no goods"):
            daily_update.main()
        documents.assert_called_once()


class ScheduleTests(unittest.TestCase):
    def test_rows(self):
        top, heading, code = daily_update.chapter_rows("import", 66, chapter(impPolicy="Restricted", impCondition="<p>Â If Rs.100</p>"))
        self.assertEqual(top["policy_conditions"], "5. Needs 1. a licence")  # one line, so the numbering stays clear
        self.assertEqual((code["policy"], code["policy_conditions"]), ("Restricted", "If Rs.100"))
        self.assertEqual(code["metadata"]["path"], "Umbrellas > Other")

    def test_compare(self):
        old = daily_update.chapter_rows("import", 66, chapter())
        stored = {
            (r["schedule_type"], r["hs_code"]): tuple({**r, **r["metadata"]}.get(f) or "" for f in daily_update.HS_FIELDS)
            for r in old
        }
        self.assertEqual(daily_update.compare(old, stored), ([], [], []))
        stored["import", "66019900"] = ("",) * 6
        changed, gone, policies = daily_update.compare(
            daily_update.chapter_rows("import", 66, chapter(impPolicy="Restricted")), stored)
        self.assertEqual([r["hs_code"] for r in changed], ["66019100"])
        self.assertEqual(gone, [("import", "66019900")])
        self.assertEqual(policies, [("import", "66019100", "Free", "Restricted")])


if __name__ == "__main__":
    unittest.main()
