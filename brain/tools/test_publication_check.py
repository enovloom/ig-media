import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from publication_check import check


class PublicationCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.now = datetime(2030, 1, 3, 1, tzinfo=timezone.utc)
        self.state = {}

    def write(self, relative, value):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def post(self, ident, scheduled, posted=None, approved=True, root="auto/queue"):
        self.write(f"{root}/{ident}/post.json", {"publishAt": scheduled, "approved": approved})
        if posted:
            self.state[ident] = {"status": "published", "postedAt": posted}

    def run_check(self):
        self.write("queue/state.json", self.state)
        return check(self.repo, self.now)

    def test_delayed_batch_uses_actual_order_and_does_not_mutate_files(self):
        self.post("a", "2030-01-02T18:00:00+09:00", "2030-01-02T22:42:00+09:00")
        self.post("b", "2030-01-02T21:00:00+09:00", "2030-01-02T22:43:00+09:00")
        self.post("c", "2030-01-02T22:00:00+09:00", "2030-01-02T22:44:00+09:00")
        self.write("queue/state.json", self.state)
        before = {str(p): p.read_bytes() for p in self.repo.rglob("*.json")}
        result = check(self.repo, self.now)
        self.assertTrue(result["ok"])
        self.assertEqual([r["id"] for r in result["latePublished"]], ["a", "b"])
        self.assertEqual(result["clusters"][0]["ids"], ["a", "b", "c"])
        self.assertEqual(result["clusters"][0]["elapsedSeconds"], 120)
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.repo.rglob("*.json")})

    def test_overdue_uses_timezone_and_excludes_held_drafts_and_future(self):
        for ident, at, approved in [("due", "2030-01-02T23:30:00+09:00", True),
                                    ("held", "2030-01-02T23:30:00+09:00", True),
                                    ("draft", "2030-01-02T23:30:00+09:00", False),
                                    ("future", "2030-01-03T12:00:00+09:00", True)]:
            self.post(ident, at, approved=approved)
        self.write("auto/hold.json", {"hold": ["held"]})
        result = self.run_check()
        self.assertEqual([r["id"] for r in result["overdue"]], ["due"])
        self.assertEqual(result["overdue"][0]["delayMinutes"], 630)

    def test_prior_publication_and_unknown_schedule_still_show_batch(self):
        self.state = {"unknown": {"status": "published", "postedAt": "2030-01-02T23:58:00+09:00"}}
        self.post("known", "2030-01-03T00:00:00+09:00", "2030-01-02T15:01:00Z")
        result = self.run_check()
        self.assertEqual(result["publishedWithoutSchedule"], ["unknown"])
        self.assertEqual(result["clusters"][0]["ids"], ["unknown", "known"])

    def test_bad_timestamps_are_not_successful_publications(self):
        self.state = {"future": {"status": "published", "postedAt": "2030-01-04T00:00:00Z"},
                      "naive": {"status": "published", "postedAt": "2030-01-02T00:00:00"},
                      "missing": {"status": "published"}}
        result = self.run_check()
        self.assertFalse(result["ok"])
        self.assertEqual(result["recentPublished"], 0)
        self.assertEqual(len(result["errors"]), 3)

    def test_failed_and_publishing_overdue_are_kept_separate(self):
        for ident, status in (("failed", "failed"), ("busy", "publishing")):
            self.post(ident, "2030-01-02T20:00:00+09:00")
            self.state[ident] = {"status": status}
        result = self.run_check()
        self.assertEqual({r["id"]: r["status"] for r in result["overdue"]},
                         {"failed": "failed", "busy": "publishing"})
        self.assertEqual(result["recentPublished"], 0)

    def test_duplicate_ids_are_invalid(self):
        self.post("same", "2030-01-03T12:00:00+09:00")
        self.post("same", "2030-01-03T12:00:00+09:00", root="queue")
        result = self.run_check()
        self.assertFalse(result["ok"])
        self.assertIn("duplicate ID", result["errors"][0]["error"])


if __name__ == "__main__":
    unittest.main()
