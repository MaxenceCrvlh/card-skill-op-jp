import datetime
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from _load import load, ROOT, FIX

scout = load("card-scout", "scout")
scout.PAUSE = 0
scout.RETRY_WAIT = 0

HERE = os.path.join(FIX, "card-scout")
EXAMPLE = os.path.join(ROOT, "card-scout", "drops.example.json")
TODAY = datetime.date(2026, 12, 17)   # the JP drops.example.json was researched on 2026-12-17


def fixture_get(calls):
    def get(url, headers=None):
        calls.append(url)
        path = os.path.join(HERE, scout.cache_key(url))
        if not os.path.isfile(path) and os.path.isfile(path[:-5] + ".html"):
            path = path[:-5] + ".html"     # the official site pages are HTML, kept as .html fixtures
        if not os.path.isfile(path):
            raise scout.HttpError(404, url)
        with open(path, "rb") as fh:
            return fh.read()
    return get


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = scout.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def example_drop(drop_id):
    with open(EXAMPLE, encoding="utf-8") as fh:
        return [d for d in json.load(fh)["drops"] if d["id"] == drop_id][0]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "cards")
        self.calls = []
        self._get = scout.http_get
        scout.http_get = fixture_get(self.calls)

    def tearDown(self):
        scout.http_get = self._get
        shutil.rmtree(self.tmp)


class Sets(Base):
    def test_cache_key_matches_the_fixture_names(self):
        self.assertEqual(scout.cache_key("https://optcgapi.com/api/allSets/"), "allSets.json")
        self.assertEqual(scout.cache_key("https://optcgapi.com/api/sets/OP-01/"), "sets_OP-01.json")
        self.assertEqual(scout.cache_key("https://en.onepiece-cardgame.com/products/?subcategory=boosters"),
                         "products_subcategory=boosters.json")

    def test_newest_sets_come_from_the_api_with_official_release_dates(self):
        sets = scout.recent_sets(os.path.join(self.dir, "cache"), newest=8)
        self.assertEqual([s["id"] for s in sets],
                         ["OP-18", "EB-05", "OP-17", "OP-16", "OP15-EB04", "EB-03", "OP14-EB04", "OP-13"])
        self.assertEqual(sets[0]["name"], "The Dominance of God")
        self.assertEqual(sets[0]["release"], "2026-11-20")
        self.assertEqual(sets[-1]["release"], "2025-11-07")
        # only the set list and the official products pages are fetched, never per-set pages
        self.assertFalse(any("/sets/OP-" in u and u.endswith("OP-18/") for u in self.calls))
        self.assertTrue(any(u.endswith("/allSets/") for u in self.calls))
        self.assertTrue(any("subcategory=boosters" in u for u in self.calls))

    def test_since_stops_at_the_first_older_sets(self):
        sets = scout.recent_sets(os.path.join(self.dir, "cache"),
                                 since=datetime.date(2026, 3, 1))
        # sets without an official release date are kept; the dated ones stop at the first older set
        self.assertEqual([s["id"] for s in sets[:5]], ["OP-18", "EB-05", "OP-17", "OP-16", "OP15-EB04"])
        self.assertTrue(all(s["release"] >= "2026-03-01" for s in sets if s["release"]))

    def test_first_run_flags_everything_then_only_new_sets(self):
        code, out, _ = run("sets", "--dir", self.dir, "--today", "2026-12-02")
        self.assertEqual(code, 0)
        self.assertIn("First run", out)
        self.assertEqual(out.count("NEW"), 8)
        state_path = os.path.join(self.dir, "state", "seen-sets.json")
        with open(state_path) as fh:
            state = json.load(fh)
        self.assertEqual(state["seen"]["OP-18"], "2026-12-02")
        code, out, _ = run("sets", "--dir", self.dir, "--today", "2026-12-09")
        self.assertIn("No new sets", out)
        self.assertNotIn("NEW ", out)
        del state["seen"]["OP-18"]
        with open(state_path, "w") as fh:
            json.dump(state, fh)
        code, out, _ = run("sets", "--dir", self.dir, "--today", "2026-12-09", "--json")
        res = json.loads(out)
        self.assertEqual(res["new"], ["OP-18"])
        self.assertEqual(res["sets"][0]["days"], -19)

    def test_full_width_bracket_product_codes_parse(self):
        dates = scout.release_dates(os.path.join(self.dir, "cache"))
        self.assertEqual(dates.get("OP-18"), "2026-11-20")   # ASCII brackets on the boosters page
        self.assertEqual(dates.get("PEB-01"), "2027-04-23")   # full-width 【】 on the JP others page
        self.assertEqual(dates.get("ST-38"), "2026-12-18")

    def test_the_cache_saves_the_second_call(self):
        cache = os.path.join(self.dir, "cache")
        scout.recent_sets(cache, newest=3)
        n = len(self.calls)
        self.assertGreater(n, 0)
        scout.recent_sets(cache, newest=3)
        self.assertEqual(len(self.calls), n)
        self.assertTrue(os.path.isfile(os.path.join(cache, "optcg", "allSets.json")))
        self.assertTrue(os.path.isfile(os.path.join(cache, "site", "products_subcategory=boosters.json")))

    def test_stops_on_429_and_403_without_retrying(self):
        for code in (429, 403):
            calls = []

            def blocked(url, headers=None):
                calls.append(url)
                raise scout.HttpError(code, url)
            scout.http_get = blocked
            with self.assertRaises(scout.ScoutError) as ctx:
                scout.fetch_json(scout.API + "/allSets/", os.path.join(self.dir, "cache"))
            self.assertIn("Stopping", str(ctx.exception))
            self.assertEqual(len(calls), 1)

    def test_a_503_gets_one_more_try_then_the_stale_cache(self):
        cache = os.path.join(self.dir, "cache")
        url = scout.API + "/sets/OP-01/"
        scout.fetch_json(url, cache)
        path = os.path.join(cache, "optcg", "sets_OP-01.json")
        old = os.path.getmtime(path) - 8 * scout.DAY
        os.utime(path, (old, old))
        calls = []

        def down(u, headers=None):
            calls.append(u)
            raise scout.HttpError(503, u)
        scout.http_get = down
        err = io.StringIO()
        with redirect_stderr(err):
            data = scout.fetch_json(url, cache)
        self.assertEqual(data[0]["set_name"], "Romance Dawn")
        self.assertEqual(len(calls), 2)
        self.assertIn("cached copy", err.getvalue())
        with self.assertRaises(scout.ScoutError):
            scout.fetch_json(scout.API + "/sets/OP-02/", cache)


class Drops(Base):
    def test_signals_parse(self):
        self.assertEqual(scout.parse_signal("chase_usd=$1,077.81"), ("chase_usd", 1077.81))
        self.assertEqual(scout.parse_signal("exclusive=yes"), ("exclusive", True))
        self.assertEqual(scout.parse_signal("preorders_sold_out=0"), ("preorders_sold_out", False))
        self.assertEqual(scout.parse_signal("limit_per_customer=2"), ("limit_per_customer", 2))
        self.assertEqual(scout.parse_signal("prior_premium_pct=55%"), ("prior_premium_pct", 55.0))
        self.assertEqual(scout.parse_signal("prior_premium_pct=unknown"), ("prior_premium_pct", None))
        for bad in ("hype=10", "exclusive=maybe", "chase_usd=lots", "chase_usd"):
            with self.assertRaises(scout.ScoutError):
                scout.parse_signal(bad)

    def test_every_drop_needs_a_source_url_and_a_real_product(self):
        with self.assertRaises(scout.ScoutError) as ctx:
            scout.make_drop("X", "booster-box", "2027-02-06", "")
        self.assertIn("--source", str(ctx.exception))
        with self.assertRaises(scout.ScoutError):
            scout.make_drop("X", "mystery-box", "2027-02-06", "https://example.com")
        with self.assertRaises(scout.ScoutError):
            scout.make_drop("X", "booster-box", "Feb 6", "https://example.com")
        d = scout.make_drop("OP-19 Booster Box", "booster-box", "2027-02-06",
                            "https://example.com/p")
        self.assertEqual(d["id"], "op-19-booster-box")
        self.assertIs(d["confirmed"], False)
        self.assertEqual(sorted(d["signals"]), sorted(scout.SIGNALS))

    def test_add_writes_drops_json_and_refuses_duplicates(self):
        args = ["add", "--dir", self.dir, "--today", "2026-12-02", "--name", "Test Booster Box",
                "--product", "booster-box", "--release", "2027-01-30", "--source", "https://example.com/a",
                "--signal", "limit_per_customer=2", "--msrp", "49.99"]
        self.assertEqual(run(*args)[0], 0)
        code, _, err = run(*args)
        self.assertEqual(code, 1)
        self.assertIn("already", err)
        self.assertEqual(run(*(args + ["--replace", "--confirmed"]))[0], 0)
        with open(os.path.join(self.dir, "drops.json")) as fh:
            data = json.load(fh)
        self.assertEqual(data["updated"], "2026-12-02")
        self.assertEqual(len(data["drops"]), 1)
        d = data["drops"][0]
        self.assertEqual((d["id"], d["msrp"], d["confirmed"]), ("test-booster-box", 49.99, True))
        self.assertEqual(d["signals"]["limit_per_customer"], 2)


class Score(unittest.TestCase):
    def test_the_points_add_up_as_documented(self):
        s, w, why, days = scout.score_drop(example_drop("op-19-booster-box"), TODAY)
        self.assertEqual(s, 20 + 20 + 10 + 15 + 15 + 10)
        self.assertTrue(w)
        self.assertEqual(days, 72)   # 2027-02-27 minus 2026-12-17
        self.assertIn("+20 chase card $500.00", why)
        self.assertIn("+10 product: booster-box", why)

    def test_capped_at_100_and_floored_at_0(self):
        best = {"product": "booster-box", "release": "2027-01-15", "confirmed": True,
                "signals": {"special_set": True, "chase_usd": 900, "exclusive": True,
                            "limit_per_customer": 1, "preorders_sold_out": True,
                            "prior_premium_pct": 180}}
        s, w, why, _ = scout.score_drop(best, TODAY)
        self.assertEqual(s, 100)
        self.assertTrue(w)
        worst = {"product": "other", "release": "2027-01-15", "confirmed": False,
                 "signals": {"prior_premium_pct": -20}}
        s, w, why, _ = scout.score_drop(worst, TODAY)
        self.assertEqual(s, 0)
        self.assertEqual(why, ["-10 comparable product sells 20% under MSRP",
                               "-5 rumour: not confirmed", "under the 75-point bar"])

    def test_worth_it_needs_the_window_as_well_as_the_score(self):
        d = {"product": "starter-deck", "confirmed": True,
             "signals": {"special_set": True, "chase_usd": 600, "preorders_sold_out": True,
                         "prior_premium_pct": 120}}
        for release, ok in (("2027-02-21", True), ("2026-12-17", True), ("2026-12-16", False),
                            ("2027-03-17", True), ("2027-03-18", False), ("", False)):
            d["release"] = release
            self.assertEqual(scout.score_drop(d, TODAY)[1], ok, release)
        self.assertEqual(scout.score_drop(d, TODAY, horizon_days=30)[1], False)

    def test_the_bar_comes_from_the_config(self):
        ff = {"product": "promo", "release": "2027-01-15", "confirmed": True,
              "signals": {"chase_usd": 100, "prior_premium_pct": 30}}
        self.assertFalse(scout.score_drop(ff, TODAY)[1])
        self.assertTrue(scout.score_drop(ff, TODAY, worth_it_score=20)[1])

    def test_config_defaults_and_the_shared_example(self):
        tmp = tempfile.mkdtemp()
        try:
            self.assertEqual(scout.load_scout_config(tmp), {"worth_it_score": 75, "horizon_days": 90})
            shutil.copy(os.path.join(ROOT, "card-budget", "config.example.json"),
                        os.path.join(tmp, "config.json"))
            cfg = scout.load_scout_config(tmp)
            self.assertIn("worth_it_score", cfg)
            self.assertIn("horizon_days", cfg)
        finally:
            shutil.rmtree(tmp)

    def test_score_command_writes_back_and_ranks_upcoming_first(self):
        tmp = tempfile.mkdtemp()
        try:
            shutil.copy(EXAMPLE, os.path.join(tmp, "drops.json"))
            code, out, _ = run("score", "--dir", tmp, "--today", "2026-12-02", "--json")
            self.assertEqual(code, 0)
            res = json.loads(out)
            ids = [d["id"] for d in res["drops"]]
            self.assertEqual(ids[0], "eb-06-booster-box")
            self.assertEqual(ids[1], "op-19-booster-box")
            self.assertEqual(ids[-2:], ["op-18-booster-box", "peb-01-premium-collection"])
            with open(os.path.join(tmp, "drops.json")) as fh:
                saved = json.load(fh)
            self.assertEqual(saved["updated"], "2026-12-02")
            by_id = dict((d["id"], d) for d in saved["drops"])
            self.assertEqual(by_id["eb-06-booster-box"]["score"], 100)
            self.assertTrue(by_id["eb-06-booster-box"]["why"])
            code, text, _ = run("score", "--dir", tmp, "--today", "2026-12-02")
            self.assertIn("(rumour)", text)
            self.assertIn("not financial advice", text)
        finally:
            shutil.rmtree(tmp)


class Example(unittest.TestCase):
    def test_the_example_drops_are_complete_and_consistent(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertGreaterEqual(len(data["drops"]), 4)
        upcoming = 0
        for d in data["drops"]:
            for key in ("id", "name", "set", "product", "release", "release_time", "msrp",
                        "confirmed", "source", "signals", "score", "worth_it", "why"):
                self.assertIn(key, d, d["id"])
            self.assertIn(d["product"], scout.PRODUCTS)
            self.assertTrue(d["source"].startswith("https://"), d["id"])
            self.assertEqual(sorted(d["signals"]), sorted(scout.SIGNALS), d["id"])
            s, w, why, days = scout.score_drop(d, TODAY)
            self.assertEqual((d["score"], d["worth_it"], d["why"]), (s, w, why), d["id"])
            upcoming += days >= 0
        self.assertGreaterEqual(upcoming, 3)
        rumours = [d["id"] for d in data["drops"] if not d["confirmed"]]
        self.assertEqual(rumours, ["peb-01-premium-collection"])


if __name__ == "__main__":
    unittest.main()
