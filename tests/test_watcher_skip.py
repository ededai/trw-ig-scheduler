"""The IGS blog watcher must queue nothing for the two posts Ed skipped (29 Nov 2026),
and must still queue a genuinely new post.

Uses the watcher's own main() and parse_blog_cards(); only fetch() (network), queue_post_igs()
(rendering and queueing) and save_seen() (disk write) are replaced, so nothing is rendered,
queued or written.

Run from the repo root with a curl-frozen /blog/ page (browser User-Agent):
    TRW_BLOG_FROZEN=/path/to/blog.html python3 -m unittest tests.test_watcher_skip -v
"""
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import igs_blog_watcher as w  # noqa: E402

SKIPPED = {
    "erp-rates-rise-at-two-locations-from-4-jan-2027-saturday-orchard-charges-may-ret",
    "exhaust-smoke-colour-singapore",
}


def run_main(html):
    """Run the watcher's main() against `html`; return (exit code, slugs it tried to queue)."""
    queued = []
    saved = []
    orig = (w.fetch, w.queue_post_igs, w.save_seen)
    w.fetch = lambda url: html
    w.queue_post_igs = lambda card: (queued.append(card["slug"]) or ["fake-id"])
    w.save_seen = lambda seen: saved.append(True)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            code = w.main()
    finally:
        w.fetch, w.queue_post_igs, w.save_seen = orig
    return code, queued


class SeenFileTests(unittest.TestCase):
    def test_both_skipped_posts_are_recorded_as_seen_with_no_queued_ids(self):
        posts = json.loads((ROOT / "blog" / "igs_seen.json").read_text())["posts"]
        for slug in SKIPPED:
            self.assertIn(slug, posts)
            self.assertEqual(posts[slug]["queued_ids"], [])
            self.assertIn("skipped on Ed's instruction 29 Nov 2026", posts[slug]["queued_at"])


@unittest.skipUnless(os.environ.get("TRW_BLOG_FROZEN"), "set TRW_BLOG_FROZEN to a curl-frozen /blog/ html file")
class FrozenLiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = Path(os.environ["TRW_BLOG_FROZEN"]).read_text(encoding="utf-8", errors="replace")

    def test_the_two_skipped_posts_are_on_the_live_page(self):
        # Guards the test: if they were not on the page the zero-queue result would prove nothing.
        orig = w.fetch
        w.fetch = lambda url: self.html
        try:
            slugs = {c["slug"] for c in w.parse_blog_cards()}
        finally:
            w.fetch = orig
        self.assertTrue(SKIPPED <= slugs)

    def test_frozen_live_page_queues_nothing(self):
        code, queued = run_main(self.html)
        self.assertEqual(code, 0)
        self.assertEqual(queued, [])

    def test_a_made_up_new_post_would_be_queued_and_only_that_one(self):
        soup = BeautifulSoup(self.html, "html.parser")
        card = soup.select_one(".post-grid a.post-card")
        fake = BeautifulSoup(str(card), "html.parser").select_one("a.post-card")
        fake["href"] = "/made-up-test-post-for-the-watcher/"
        fake.select_one(".pc-body h3").string = "Made up test post for the watcher"
        card.insert_before(fake)
        code, queued = run_main(str(soup))
        self.assertEqual(code, 0)
        self.assertEqual(queued, ["made-up-test-post-for-the-watcher"])

    def test_without_the_seen_entries_exactly_the_two_posts_would_queue(self):
        # Proves the zero above comes from the seen entries, not from a broken selector.
        seen = w.load_seen()
        saved_posts = dict(seen["posts"])
        for slug in SKIPPED:
            seen["posts"].pop(slug)
        orig = w.load_seen
        w.load_seen = lambda: seen
        try:
            code, queued = run_main(self.html)
        finally:
            w.load_seen = orig
        self.assertEqual(code, 0)
        self.assertEqual(set(queued), SKIPPED)
        self.assertEqual(len(queued), 2)
        self.assertTrue(set(saved_posts) >= SKIPPED)


if __name__ == "__main__":
    unittest.main()
