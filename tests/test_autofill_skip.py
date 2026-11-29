"""igs_autofill.py must never pick a post marked "skipped": true in blog/igs_seen.json.

Run from the repo root: python3 -m unittest tests.test_autofill_skip -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import igs_autofill as a  # noqa: E402


class AutofillPoolTests(unittest.TestCase):
    def pool(self, posts):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "igs_seen.json"
            f.write_text(json.dumps({"posts": posts}))
            orig = a.SEEN_FILE
            a.SEEN_FILE = f
            try:
                return a.load_blog_posts()
            finally:
                a.SEEN_FILE = orig

    def test_skipped_post_is_not_in_pool_and_ordinary_post_is(self):
        pool = self.pool({
            "skip-me": {"queued_ids": [], "title": "Skipped", "skipped": True},
            "ordinary": {"queued_ids": ["x"], "title": "Ordinary"},
            "explicit-false": {"queued_ids": [], "title": "Not skipped", "skipped": False},
        })
        self.assertNotIn("skip-me", pool)
        self.assertEqual(set(pool), {"ordinary", "explicit-false"})
        self.assertEqual(pool["ordinary"]["title"], "Ordinary")

    def test_skipped_post_is_never_picked(self):
        pool = self.pool({
            "skip-me": {"title": "Skipped", "skipped": True},
            "ordinary": {"title": "Ordinary"},
        })
        picks = {a.pick_blog_post(pool, []) for _ in range(200)}
        self.assertEqual(picks, {"ordinary"})

    def test_the_two_real_skipped_posts_are_out_of_the_real_pool(self):
        pool = a.load_blog_posts()
        self.assertNotIn("exhaust-smoke-colour-singapore", pool)
        self.assertNotIn(
            "erp-rates-rise-at-two-locations-from-4-jan-2027-saturday-orchard-charges-may-ret", pool
        )
        self.assertIn("first-car-service-singapore-what-happens", pool)


if __name__ == "__main__":
    unittest.main()
