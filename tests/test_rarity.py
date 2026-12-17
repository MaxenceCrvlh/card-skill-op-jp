import io
import json
import os
import shutil
import tempfile
import time
import unittest
from contextlib import redirect_stdout, redirect_stderr

from _load import load, ROOT, FIX

chase = load("card-rarity", "chase")
chase.PAUSE = 0
chase.RETRY_WAIT = 0

HERE = os.path.join(FIX, "card-rarity")
RATES = os.path.join(ROOT, "card-rarity", "rates.example.json")
# One Piece TCG rarity codes (OPTCG API /api/sets/{id}/ rows)
OPTCG_RARITIES = {"C", "UC", "R", "SR", "L", "SEC", "SP CARD", "TR", "P"}


def fixture(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return json.load(fh)


def fixture_get(calls):
    def get(url, headers=None):
        calls.append(url)
        path = os.path.join(HERE, chase.cache_key(url))
        if not os.path.isfile(path):
            raise chase.HttpError(404, url)
        with open(path, "rb") as fh:
            return fh.read()
    return get


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = chase.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "cards")
        self.cache = os.path.join(self.dir, "cache")
        self.calls = []
        self._get = chase.http_get
        chase.http_get = fixture_get(self.calls)

    def tearDown(self):
        chase.http_get = self._get
        shutil.rmtree(self.tmp)


class Logic(unittest.TestCase):
    def test_variant_of_reads_the_printing_from_the_name(self):
        self.assertEqual(chase.variant_of({"card_name": "Shanks"}), "regular")
        self.assertEqual(chase.variant_of({"card_name": "Shanks (Parallel)"}), "parallel")
        self.assertEqual(chase.variant_of({"card_name": "Shanks (Parallel) (Manga) (Alternate Art)"}), "manga")
        self.assertEqual(chase.variant_of({}), "regular")

    def test_priced_row_prefers_manga_then_parallel_then_regular(self):
        rows = fixture("sets_card_OP01-120.json") if False else None  # card rows live in card-price fixtures
        with open(os.path.join(FIX, "card-price", "sets_card_OP01-120.json"), encoding="utf-8") as fh:
            rows = json.load(fh)
        p = chase.priced_row(rows)
        self.assertEqual((p["card_name"], p["market_price"]), ("Shanks (Parallel) (Manga) (Alternate Art)", 1532.8))
        p = chase.priced_row(rows, prefer="regular")
        self.assertEqual((p["card_name"], p["market_price"]), ("Shanks", 4.18))
        p = chase.priced_row(rows, prefer="parallel")
        self.assertEqual(p["market_price"], 70.43)
        empty = chase.priced_row([{"card_name": "Nami (Parallel)", "market_price": None}])
        self.assertIsNone(empty)

    def test_local_number_and_card_view(self):
        self.assertEqual(chase.local_number({"card_set_id": "OP01-121"}), 121)
        self.assertEqual(chase.local_number({"card_set_id": "OP01-001"}), 1)
        self.assertIsNone(chase.local_number({"card_set_id": "bogus"}))
        row = fixture("sets_filtered_set_id=OP-01_rarity=SEC.json")[0]
        v = chase.card_view(row)
        self.assertEqual((v["id"], v["name"], v["local_id"], v["rarity"], v["variant"], v["usd"]),
                         ("OP01-121", "Yamato", 121, "SEC", "regular", 4.77))
        self.assertEqual(v["updated"], "2026-12-16")

    def test_pull_rates_in_three_spellings(self):
        self.assertAlmostEqual(chase.chance_per_pack({"one_in": 45}), 1 / 45.0)
        self.assertAlmostEqual(chase.chance_per_pack({"per_pack": 0.022}), 0.022)
        self.assertAlmostEqual(chase.chance_per_pack(180), 1 / 180.0)
        self.assertAlmostEqual(chase.chance_per_pack(0.5), 0.5)
        self.assertIsNone(chase.chance_per_pack({"one_in": None}))
        self.assertIsNone(chase.chance_per_pack(None))

    def test_expected_value_is_chance_times_tier_average(self):
        tiers = {"A": [{"usd": 100.0}, {"usd": 50.0}, {"usd": None}],
                 "B": [{"usd": 2.0}, {"usd": 4.0}],
                 "C": [{"usd": None}]}
        res = chase.expected_value(tiers, {"A": {"one_in": 50}, "B": {"per_pack": 0.25},
                                           "C": {"one_in": 10}, "D": {"one_in": None}})
        self.assertAlmostEqual(res["ev"], 75.0 / 50 + 3.0 * 0.25)
        a = res["rows"][0]
        self.assertEqual((a["cards"], a["priced"], a["avg_usd"]), (3, 2, 75.0))
        self.assertEqual(res["left_out"], ["C (no cards with a price)", "D (no published rate)"])

    def test_ranking_puts_unpriced_cards_last(self):
        cards = [{"id": "a", "usd": None}, {"id": "b", "usd": 5.0}, {"id": "c", "usd": 50.0}]
        self.assertEqual([c["id"] for c in chase.rank_cards(cards)], ["c", "b", "a"])
        self.assertEqual([c["id"] for c in chase.rank_cards(cards, 1)], ["c"])

    def test_tier_urls_use_the_filtered_endpoint_and_match_the_cache(self):
        url = chase.tier_url("OP-01", "SP CARD")
        self.assertEqual(url, "https://optcgapi.com/api/sets/filtered/?set_id=OP-01&rarity=SP%20CARD")
        self.assertEqual(chase.cache_key(url), "sets_filtered_set_id=OP-01_rarity=SP_CARD.json")
        self.assertEqual(chase.cache_key(chase.tier_url("OP-01", "SEC")),
                         "sets_filtered_set_id=OP-01_rarity=SEC.json")


class RomanceDawn(Base):
    def test_scan_finds_the_rare_tiers(self):
        info, found = chase.scan_set("OP01", chase.CHASE_TIERS, self.cache)
        self.assertEqual(info["name"], "Romance Dawn")
        self.assertEqual(info["id"], "OP-01")
        self.assertEqual(info["cards"], 154)
        # SP CARD and TR answer 404 on this set: the tool reads that as an empty tier
        self.assertEqual(dict((t, len(c)) for t, c in found.items()), {"SEC": 5, "L": 16, "SR": 20})

    def test_shanks_tops_the_chase_list(self):
        info, found = chase.scan_set("OP01", chase.CHASE_TIERS, self.cache)
        top = chase.rank_cards([c for cs in found.values() for c in cs], 3)
        self.assertEqual([(c["id"], c["name"], c["usd"], c["variant"]) for c in top],
                         [("OP01-120", "Shanks (Parallel) (Manga) (Alternate Art)", 1532.8, "manga"),
                          ("OP01-001", "Roronoa Zoro (001) (Parallel)", 644.09, "parallel"),
                          ("OP01-002", "Trafalgar Law (002) (Parallel)", 471.12, "parallel")])
        self.assertEqual(top[0]["rarity"], "SEC")
        text = chase.render_set(info, found, 3)
        self.assertIn("Shanks", text)
        self.assertIn("1,532.80", text)
        self.assertIn("SEC", text)

    def test_set_command_json(self):
        code, out, _ = run("set", "OP-01", "--dir", self.dir, "--top", "2", "--json")
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual([c["id"] for c in res["top"]], ["OP01-120", "OP01-001"])
        self.assertEqual(res["tiers"]["SEC"], 5)

    def test_tiers_command_needs_no_prices(self):
        code, out, _ = run("tiers", "OP-01", "--dir", self.dir)
        self.assertEqual(code, 0)
        self.assertIn("SEC", out)
        self.assertIn("L", out)
        self.assertFalse(any("/sets/card/" in u for u in self.calls))

    def test_expected_value_per_pack_with_the_example_rates(self):
        code, out, _ = run("ev", "OP-01", "--dir", self.dir, "--rates", RATES,
                           "--pack-price", "4.99", "--json")
        self.assertEqual(code, 0)
        res = json.loads(out)
        sec = fixture("sets_filtered_set_id=OP-01_rarity=SEC.json")
        sec_avg = sum(r["market_price"] for r in sec) / len(sec)
        hyper = fixture("sets_filtered_set_id=OP-01_rarity=L.json")
        sr = fixture("sets_filtered_set_id=OP-01_rarity=SR.json")
        rows = dict((r["tier"], r) for r in res["rows"])
        self.assertAlmostEqual(rows["SEC"]["avg_usd"], sec_avg)
        self.assertAlmostEqual(rows["SEC"]["ev_usd"], sec_avg / 24)
        self.assertAlmostEqual(rows["L"]["ev_usd"], sum(r["market_price"] for r in hyper) / len(hyper) / 12)
        self.assertAlmostEqual(rows["SR"]["ev_usd"], sum(r["market_price"] for r in sr) / len(sr) / 8)
        self.assertIsNone(rows["SP CARD"]["ev_usd"])
        self.assertIsNone(rows["TR"]["ev_usd"])
        self.assertEqual(res["left_out"], ["SP CARD (no published rate)", "TR (no published rate)"])
        total = sum(r["ev_usd"] for r in res["rows"] if r["ev_usd"] is not None)
        self.assertAlmostEqual(res["ev"], total)
        self.assertAlmostEqual(res["ev_pct_of_pack_price"], 100 * total / 4.99)
        code, text, _ = run("ev", "OP-01", "--dir", self.dir, "--rates", RATES, "--pack-price", "4.99")
        self.assertIn("ESTIMATES", text)
        self.assertIn("Not financial advice", text)

    def test_ev_warns_when_the_rates_are_for_another_set(self):
        rates = os.path.join(self.tmp, "r.json")
        with open(rates, "w") as fh:
            json.dump({"set": "OP-05", "rates": {"SEC": {"one_in": 100}}}, fh)
        code, _, err = run("ev", "OP-01", "--dir", self.dir, "--rates", rates)
        self.assertEqual(code, 0)
        self.assertIn("rates for OP-05", err)


class Politeness(Base):
    def test_the_cache_expires_after_a_week(self):
        chase.scan_set("OP01", ["SEC"], self.cache)
        n = len(self.calls)
        self.assertEqual(n, 3)          # allSets + the set + one tier; no per-card calls
        folder = os.path.join(self.cache, "optcg")
        two_days = time.time() - 8 * chase.DAY
        for name in os.listdir(folder):
            os.utime(os.path.join(folder, name), (two_days, two_days))
        self.calls[:] = []
        chase.scan_set("OP01", ["SEC"], self.cache)
        self.assertEqual(len(self.calls), 3)   # everything was stale: fetched again
        self.calls[:] = []
        chase.scan_set("OP01", ["SEC"], self.cache)
        self.assertEqual(len(self.calls), 0)   # fresh again: served from the cache

    def test_a_429_stops_the_scan(self):
        def blocked(url, headers=None):
            raise chase.HttpError(429, url)
        chase.http_get = blocked
        code, _, err = run("set", "OP-01", "--dir", self.dir)
        self.assertEqual(code, 1)
        self.assertIn("429", err)
        self.assertIn("Stopping", err)


class Example(unittest.TestCase):
    def test_rates_example_is_labelled_and_sourced(self):
        with open(RATES, encoding="utf-8") as fh:
            doc = json.load(fh)
        self.assertIn("ESTIMATES", doc["label"])
        self.assertIn("ESTIMATES", doc["_note"])
        self.assertTrue(doc["source"].startswith("https://"))
        self.assertEqual(doc["set"], "OP-01")
        self.assertTrue(set(doc["rates"]) <= OPTCG_RARITIES)
        self.assertEqual(doc["rates"]["SEC"], {"one_in": 24})
        self.assertIsNone(doc["rates"]["TR"]["one_in"])


if __name__ == "__main__":
    unittest.main()
