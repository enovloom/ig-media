"""Synthetic snapshot fixtures. No external calls, account data or live posts."""
import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import snapshot
from scenepalette_review import review


class ScenePaletteMetricsTests(unittest.TestCase):
    def setUp(self):
        self.spec = {
            "visualFormat": "scenepalette_v1", "type": "reel",
            "hook": ["Cover"], "coverTitle": "Title", "alternativeHook": ["Unused"],
            "frames": [{"lines": ["First", "line"], "seconds": 1.8}, {"lines": ["Later"]}],
        }

    def test_unknown_opening_is_not_the_cover(self):
        for frames in (None, [], [{}], [{"lines": "wrong shape"}]):
            info = snapshot.opening(dict(self.spec, frames=frames), "REELS")
            self.assertIsNone(info["text"])
            self.assertEqual(info["cover"], "Cover")
        self.assertIsNone(snapshot.opening(self.spec, "FEED")["text"])
        self.assertIsNone(snapshot.opening({"hook": ["Legacy"]}, "REELS"))

    def test_carousel_uses_the_rendered_cover(self):
        spec = dict(self.spec, type="carousel", slides=[{"lines": ["Unused"]}])
        info = snapshot.opening(spec, "FEED")
        self.assertEqual(info["text"], "Cover")
        self.assertIsNone(info["seconds"])

    def test_snapshot_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def put(key, obj):
                path = root / key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(obj), encoding="utf-8")

            put("meta.json", {"fetchedAt": "2030-01-04T02:00:00Z"})
            put("media.json", {"data": [{"id": "demo", "media_product_type": "REELS",
                                         "timestamp": "2030-01-01T00:00:00+0000"}]})
            put("media_insights.json", {"demo": {"reach": 10, "saved": 2}})
            put("queue/state.json", {"example": {"mediaId": "demo"}})
            put("auto/queue/example/scenes.json", self.spec)
            out, flat = root / "rows.json", root / "history.csv"
            args = ["snapshot.py", "--repo", tmp, "--data", tmp, "--json", str(out), "--csv", str(flat)]
            with patch("sys.argv", args), contextlib.redirect_stdout(io.StringIO()):
                snapshot.main()
            row = json.loads(out.read_text(encoding="utf-8"))[0]
            self.assertEqual(row["hook"], "First / line")
            self.assertEqual(row["opening"]["seconds"], 1.8)
            self.assertEqual(row["opening"]["cover_title"], "Title")
            with flat.open(encoding="utf-8") as fh:
                table = csv.DictReader(fh)
                self.assertEqual(table.fieldnames, snapshot.FIELDS)
                self.assertEqual(next(table)["hook"], "First / line")
            result = review([row], root)["posts"][0]
            self.assertIsNone(result["follows_per_reach"])
            self.assertEqual(result["saved_per_reach"], 0.2)

    def test_unavailable_and_zero_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [{"age_h": 25, "reach": n, "follows": k}
                    for n, k in [(0, 0), (None, 1), (5, 0), (5, 1)]]
            result = review(rows, Path(tmp))["posts"]
            self.assertEqual([r["follows_per_reach"] for r in result], [None, None, 0, 0.2])
