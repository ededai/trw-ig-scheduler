"""Plural search tests for blog/trw_search.py rank() (audit fix, SCOPE row 50).

Run from the repo root:
    python3 -m unittest tests.test_search_plural -v

The JS is taken from the real build_search_bar() output and run in node, so the
test fails if the shipped string is wrong. The old rule is the unchanged inner
function rk0() (rank() minus the singular retry).

Optional live-index check (snapshot of 28 Nov 2026): set TRW_BLOG_FROZEN to a
curl-frozen copy of https://therightworkshop.com/blog/ and the same assertions
run against its window.TRW_SEARCH_CORPUS.
"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blog"))
import trw_search  # noqa: E402


def rank_js() -> str:
    html = trw_search.build_search_bar([{"n": "x", "u": "/x", "k": ""}], "blog", "x")
    i = html.index("function rank(q)")
    j = html.index("function highlight")
    return html[i:j]


def run_node(corpus, queries):
    """Return {query: {"new": [titles], "old": [titles]}} using the shipped JS."""
    script = (
        "var corpus=" + json.dumps(corpus) + ";"
        + rank_js()
        + "var qs=" + json.dumps(queries) + ";var out={};"
        "qs.forEach(function(q){out[q]={new:rank(q).map(function(x){return x.n}),"
        "old:rk0(q).map(function(x){return x.n})}});"
        "console.log(JSON.stringify(out));"
    )
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


FIXTURE = [
    {"n": "Brake Pads: When to Replace Them", "u": "/b1/", "k": "brake pads service"},
    {"n": "Brake Fluid Change Explained", "u": "/b2/", "k": "brake fluid"},
    {"n": "Why Your Brake Light Is On", "u": "/b3/", "k": "warning light"},
    {"n": "Car Battery Replacement Cost", "u": "/c1/", "k": "battery power"},
    {"n": "Tyre & Battery Checks", "u": "/c2/", "k": "tyre"},
    {"n": "ERP rates rise", "u": "/d1/", "k": "erp road tax"},
    {"n": "New COE proposal", "u": "/d2/", "k": "coe"},
    {"n": "Renew your COE", "u": "/d3/", "k": "coe"},
    {"n": "Wireless charging", "u": "/d4/", "k": "phone"},
    {"n": "Car Sales Tax Rules", "u": "/d5/", "k": "tax"},
    {"n": "Weekly workshop notes", "u": "/d6/", "k": "news"},
    {"n": "Tyres in the rain", "u": "/e1/", "k": ""},
]

T = {i["n"]: i for i in FIXTURE}


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_node(
            FIXTURE,
            ["brakes", "batteries", "news", "less", "brake", "erp", "zzzz", "cars",
             "tyres", "brakes pads", "BRAKES", " brakes ", "", "brake pads"],
        )

    def test_brakes_finds_both_brake_title_posts_and_old_found_none(self):
        self.assertEqual(self.r["brakes"]["old"], [])
        self.assertEqual(
            self.r["brakes"]["new"],
            ["Brake Fluid Change Explained", "Brake Pads: When to Replace Them",
             "Why Your Brake Light Is On"],
        )

    def test_batteries_finds_battery_posts(self):
        self.assertEqual(self.r["batteries"]["old"], [])
        self.assertEqual(
            self.r["batteries"]["new"], ["Car Battery Replacement Cost", "Tyre & Battery Checks"]
        )

    def test_news_is_exactly_the_literal_match(self):
        self.assertEqual(self.r["news"]["old"], ["Weekly workshop notes"])
        self.assertEqual(self.r["news"]["new"], ["Weekly workshop notes"])

    def test_less_is_exactly_the_literal_match(self):
        self.assertEqual(self.r["less"]["old"], ["Wireless charging"])
        self.assertEqual(self.r["less"]["new"], ["Wireless charging"])

    def test_four_letter_word_with_no_literal_match_is_not_retried(self):
        # "cars" would become "car" and match many titles if 4-letter words were retried.
        self.assertEqual(self.r["cars"]["new"], [])

    def test_brake_and_erp_unchanged_and_tier_order_kept(self):
        for q in ("brake", "erp", "brake pads"):
            self.assertEqual(self.r[q]["new"], self.r[q]["old"], q)
        # tier order: title-prefix (sorted), then other title hits, then keyword-only hits
        self.assertEqual(
            self.r["brake"]["new"],
            ["Brake Fluid Change Explained", "Brake Pads: When to Replace Them",
             "Why Your Brake Light Is On"],
        )
        self.assertEqual(self.r["erp"]["new"], ["ERP rates rise"])

    def test_retry_only_when_the_typed_query_returns_nothing(self):
        # "tyres" matches "Tyres in the rain" as typed; the singular "tyre" would also
        # match "Tyre & Battery Checks". The retry must not run.
        self.assertEqual(self.r["tyres"]["new"], ["Tyres in the rain"])

    def test_no_match_stays_empty(self):
        self.assertEqual(self.r["zzzz"]["new"], [])
        self.assertEqual(self.r[""]["new"], [])

    def test_multiword_case_and_spaces(self):
        self.assertEqual(self.r["brakes pads"]["new"], ["Brake Pads: When to Replace Them"])
        self.assertEqual(self.r["BRAKES"]["new"], self.r["brakes"]["new"])
        self.assertEqual(self.r[" brakes "]["new"], self.r["brakes"]["new"])

    def test_prefix_tier_comes_before_title_tier_on_retry(self):
        corpus = [
            {"n": "Tips", "u": "/1/", "k": "battery"},
            {"n": "Your battery guide", "u": "/2/", "k": ""},
            {"n": "Battery care", "u": "/3/", "k": ""},
        ]
        r = run_node(corpus, ["batteries"])
        self.assertEqual(r["batteries"]["old"], [])
        self.assertEqual(r["batteries"]["new"], ["Battery care", "Your battery guide", "Tips"])


@unittest.skipUnless(os.environ.get("TRW_BLOG_FROZEN"), "set TRW_BLOG_FROZEN to a curl-frozen /blog/ html file")
class LiveIndexTests(unittest.TestCase):
    """Snapshot of the live /blog/ index on 28 Nov 2026 (71 cards)."""

    @classmethod
    def setUpClass(cls):
        html = Path(os.environ["TRW_BLOG_FROZEN"]).read_text(encoding="utf-8", errors="replace")
        # Live /blog/ fills the corpus in a trailing script: var add=[...];for(...)c.push(add[i])
        m = re.search(r"var add=(\[.*?\]);for\(var i=0;i<add\.length", html, re.S)
        if not m:  # generated form: window.TRW_SEARCH_CORPUS=[...];
            m = re.search(r"window\.TRW_SEARCH_CORPUS=(\[.+?\]);</script>", html, re.S)
        assert m, "no TRW_SEARCH_CORPUS in frozen html"
        cls.corpus = json.loads(m.group(1))
        assert len(cls.corpus) > 50, "corpus looks truncated"
        cls.r = run_node(cls.corpus, ["brakes", "batteries", "news", "less", "brake", "erp"])

    def counts(self, q):
        return len(self.r[q]["old"]), len(self.r[q]["new"])

    def test_counts(self):
        self.assertEqual(self.counts("brakes"), (0, 2))
        self.assertEqual(self.counts("batteries"), (0, 5))
        self.assertEqual(self.counts("news"), (0, 0))
        self.assertEqual(self.counts("less"), (0, 0))

    def test_brake_and_erp_identical(self):
        for q in ("brake", "erp"):
            self.assertEqual(self.r[q]["new"], self.r[q]["old"], q)


if __name__ == "__main__":
    unittest.main()
