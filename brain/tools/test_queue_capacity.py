import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from queue_check import check


class QueueCapacityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.now = datetime(2030, 1, 3, 0, tzinfo=timezone.utc)
        self.state = {}
        self.put("brain/settings.json", {"postsPerDay": 4})

    def put(self, path, data):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data))

    def post(self, ident, at, *, posted=None, status=None, sales=False, approved=True):
        self.put(f"auto/queue/{ident}/post.json", {
            "publishAt": at, "approved": approved, "captionFile": "caption.txt",
            "brain": {"offerId": "sample"} if sales else {},
            "source": "https://example.com" if sales else None,
        })
        (self.repo / f"auto/queue/{ident}/caption.txt").write_text("Example")
        self.put("brain/commerce.json", {"offers": {"sample": {"url": "https://example.com"}}})
        if posted or status:
            self.state[ident] = {"status": status or "published"}
            if posted:
                self.state[ident]["postedAt"] = posted

    def run_check(self):
        self.put("queue/state.json", self.state)
        return check(self.repo, self.now)

    def test_next_day_backlog_and_reschedule_without_double_counting(self):
        for ident in ("delayed-a", "delayed-b"):
            self.post(ident, "2030-01-02T22:00:00+09:00", posted="2030-01-02T19:00:00Z")
        for hour in (12, 18, 21, 22):
            self.post(f"new-{hour}", f"2030-01-03T{hour}:00:00+09:00")
        result = self.run_check()
        self.assertFalse(result["ok"])
        self.assertEqual(result["projectedDays"], {"2030-01-03": 6})
        self.assertEqual(result["publishedDays"], {"2030-01-03": 2})
        for hour in (21, 22):
            self.post(f"new-{hour}", f"2030-01-04T{hour}:00:00+09:00")
        before = {str(p): p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        result = check(self.repo, self.now)
        self.assertTrue(result["ok"])
        self.assertEqual(result["projectedDays"], {"2030-01-03": 4, "2030-01-04": 2})
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.repo.rglob("*") if p.is_file()})

    def test_held_published_sale_still_consumes_actual_day_sales_cap(self):
        self.post("delayed", "2030-01-02T22:00:00+09:00", posted="2030-01-03T04:00:00+09:00", sales=True)
        self.post("next", "2030-01-03T18:00:00+09:00", sales=True)
        self.put("auto/hold.json", {"hold": ["delayed"]})
        result = self.run_check()
        self.assertEqual(result["projectedSalesDays"], {"2030-01-03": 2})
        self.assertTrue(any("actual-day sales CTA cap" in error for error in result["errors"]))

    def test_unpublished_backlog_counts_today_but_old_publishing_is_unknown(self):
        for ident in ("backlog", "held", "draft", "failed", "uncertain"):
            self.post(ident, "2030-01-02T22:00:00+09:00", approved=ident != "draft",
                      status={"failed": "failed", "uncertain": "publishing"}.get(ident))
        self.put("auto/hold.json", {"hold": ["held"]})
        result = self.run_check()
        self.assertTrue(result["ok"])
        self.assertEqual(result["projectedDays"], {"2030-01-03": 1})
        self.assertEqual(result["uncertainPublishing"], ["uncertain"])

    def test_missing_or_invalid_actual_time_is_not_zero(self):
        for timestamp in (None, "2030-01-03T04:00:00", "2030-01-04T04:00:00+09:00"):
            with self.subTest(timestamp=timestamp):
                self.state = {"bad": {"status": "published", "postedAt": timestamp}}
                self.assertFalse(self.run_check()["ok"])

    def test_unknown_published_id_counts_but_sales_classification_is_unknown(self):
        self.state = {"missing-folder": {"status": "published", "postedAt": "2030-01-03T04:00:00+09:00"}}
        result = self.run_check()
        self.assertEqual(result["projectedDays"], {"2030-01-03": 1})
        self.assertFalse(result["ok"])
        self.assertTrue(any("cannot verify sales CTA cap" in error for error in result["errors"]))


if __name__ == "__main__":
    unittest.main()
