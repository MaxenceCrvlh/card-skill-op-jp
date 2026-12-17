import datetime
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout

from _load import load, FIX

binder = load("card-collect", "binder")
FX = os.path.join(FIX, "card-collect")
D = datetime.date
TODAY = D(2026, 12, 2)


def fixture(name):
    with open(os.path.join(FX, name), encoding="utf-8") as fh:
        return json.load(fh)


def collection():
    return binder.read_csv(os.path.join(FX, "collection.csv"))


def prices():
    return binder.read_prices(os.path.join(FX, "prices.csv"))


class FakeOptcg(object):
    """Stands in for binder.http_get: serves the real responses saved in the fixtures."""

    def __init__(self):
        self.calls = []

    def __call__(self, url, headers=None):
        self.calls.append(url)
        tail = url.split("/api/", 1)[1]
        name = tail.replace("/", "_").strip("_") + ".json"
        path = os.path.join(FX, name)
        if not os.path.exists(path):
            raise binder.CollectError("not found on the OPTCG API: %s" % url)
        with open(path, "rb") as fh:
            return fh.read()


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = binder.main(args)
    return code, out.getvalue(), err.getvalue()


class Lookup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.d = os.path.join(self.tmp, "cards")
        self.fake = FakeOptcg()
        self._get = binder.http_get
        binder.http_get = self.fake

    def tearDown(self):
        binder.http_get = self._get
        shutil.rmtree(self.tmp)

    def test_card_fields_from_a_real_optcg_card(self):
        f = binder.card_fields(fixture("sets_card_OP01-120.json"))
        self.assertEqual((f["name"], f["set"], f["rarity"]), ("Shanks", "Romance Dawn", "SEC"))
        self.assertEqual(f["variant"], "")          # several printings: the caller picks
        self.assertEqual(f["variants"], ["regular", "parallel", "manga"])
        f = binder.card_fields(fixture("sets_card_OP01-119.json"))
        self.assertEqual((f["name"], f["set"], f["rarity"], f["variant"]),
                         ("Thunder Bagua", "Romance Dawn", "R", "regular"))

    def test_add_looks_the_card_up_once_then_uses_the_cache(self):
        code, out, _ = run(["--dir", self.d, "--today", "2026-12-02", "add", "OP01-119", "--cost", "0.25",
                            "--bought-on", "2026-04-18", "--store", "eBay"])
        self.assertEqual(code, 0)
        self.assertIn("Added 1 x Thunder Bagua (Romance Dawn, OP01-119", out)
        rows = binder.read_csv(os.path.join(self.d, "collection.csv"))
        self.assertEqual(rows[0]["variant"], "regular")
        self.assertEqual(rows[0]["cost_each"], "0.25")
        self.assertTrue(os.path.exists(os.path.join(self.d, "cache", "collect-card-OP01-119.json")))
        self.assertEqual(self.fake.calls, ["https://optcgapi.com/api/sets/card/OP01-119/"])
        run(["--dir", self.d, "add", "OP01-119", "--cost", "0.30"])
        self.assertEqual(len(self.fake.calls), 1)
        self.assertEqual(len(binder.read_csv(os.path.join(self.d, "collection.csv"))), 2)

    def test_sealed_and_offline_adds_need_a_name(self):
        code, _, err = run(["--dir", self.d, "add", "sealed/op18-booster-box", "--cost", "110"])
        self.assertEqual(code, 1)
        self.assertIn("pass --name", err)
        code, _, _ = run(["--dir", self.d, "add", "sealed/op18-booster-box", "--cost", "110", "--qty", "2",
                          "--name", "OP-18 Booster Box"])
        self.assertEqual(code, 0)
        self.assertEqual(self.fake.calls, [])
        code, _, err = run(["--dir", self.d, "add", "OP01-119", "--cost", "1", "--offline"])
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.calls, [])

    def test_a_stale_cache_beats_a_failed_fetch(self):
        run(["--dir", self.d, "add", "OP01-119", "--cost", "0.25"])
        path = os.path.join(self.d, "cache", "collect-card-OP01-119.json")
        os.utime(path, (0, 0))

        def down(url, headers=None):
            raise binder.CollectError("could not reach optcgapi.com")
        binder.http_get = down
        self.assertEqual(binder.card_info(self.d, "OP01-119")[0]["card_name"], "Thunder Bagua")
        with self.assertRaises(binder.CollectError):
            binder.card_info(self.d, "OP01-121")

    def test_set_completion_against_the_real_set_list(self):
        p = binder.set_progress(binder.set_info(self.d, "OP01"), collection())
        self.assertEqual((p["name"], p["total"], p["official"]), ("Romance Dawn", 154, 121))
        # the set lists one row per printing, so an owned card can appear several times
        self.assertEqual(sorted(set(c["id"] for c in p["owned"])), ["OP01-060", "OP01-120", "OP01-121"])
        self.assertEqual((len(p["owned"]), len(p["missing"]), p["owned_main"]), (7, 147, 3))
        self.assertEqual(p["pct"], 2.5)
        code, out, _ = run(["--dir", self.d, "set", "OP-01"])
        self.assertIn("you own 0 of 121 distinct cards", out)


class NetworkDoor(unittest.TestCase):
    def test_it_stops_on_429_and_says_so(self):
        real = binder.urllib.request.urlopen

        def blocked(req, timeout=None):
            self.assertIn("card-skill-op/1.0", req.get_header("User-agent"))
            self.assertEqual(timeout, 20)
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, None)
        binder.urllib.request.urlopen = blocked
        try:
            with self.assertRaises(binder.CollectError) as cm:
                binder.http_get("https://optcgapi.com/api/sets/card/OP01-119/")
        finally:
            binder.urllib.request.urlopen = real
        self.assertIn("429", str(cm.exception))
        self.assertIn("no retries", str(cm.exception))


class Rows(unittest.TestCase):
    def test_ids_and_values_are_checked(self):
        ok = binder.new_row("OP01-121", 1, 100, TODAY, name="Yamato")
        self.assertEqual((ok["kind"], ok["status"], ok["bought_on"]), ("card", "held", "2026-12-02"))
        self.assertEqual(binder.new_row("sealed/op18-booster-box", 2, 110, TODAY, name="x")["kind"], "sealed")
        for bad in (("Yamato", 1, 1), ("sealed/OP-18 Box", 1, 1), ("OP01-121", 0, 1), ("OP01-121", 1, -5)):
            with self.assertRaises(binder.CollectError, msg=str(bad)):
                binder.new_row(bad[0], bad[1], bad[2], TODAY, name="x")
        with self.assertRaises(binder.CollectError):
            binder.new_row("OP01-121", 1, 1, TODAY, name="x", status="sold")


class Value(unittest.TestCase):
    def test_the_example_binder(self):
        v = binder.valuation(collection(), prices(), TODAY)
        t = v["totals"]
        self.assertEqual((t["items"], t["cost"], t["value"], t["gain"]), (4, 1520.30, 1505.54, -14.76))
        yam = [x for x in v["rows"] if x["item_id"] == "OP01-121"][0]
        self.assertEqual((yam["price"], yam["price_date"], yam["source"]), (100.13, "2026-12-02", "optcg-market"))
        self.assertEqual(yam["gain"], 0.13)
        etb = [x for x in v["rows"] if x["item_id"] == "sealed/op18-booster-box"][0]
        self.assertEqual((etb["qty"], etb["value"]), (2, 155.04))

    def test_unpriced_items_are_listed_not_guessed(self):
        coll = collection() + [{"item_id": "OP01-028", "name": "Nami", "kind": "card", "qty": "1",
                                "cost_each": "2.00", "status": "held"}]
        v = binder.valuation(coll, prices(), TODAY)
        self.assertEqual([x["item_id"] for x in v["unpriced"]], ["OP01-028"])
        self.assertEqual(v["totals"]["value"], 1505.54)
        self.assertIn("Unpriced", binder.value_report(v, TODAY))

    def test_newest_price_and_source_order(self):
        rows = prices() + [
            {"date": D(2026, 12, 2), "item_id": "OP01-121", "variant": "parallel", "source": "user", "price": 999.0},
            {"date": D(2026, 12, 3), "item_id": "OP01-120", "variant": "manga", "source": "ebay-sold", "price": 1500.0}]
        self.assertEqual(binder.latest_price(rows, "OP01-121")[:3], (100.13, D(2026, 12, 2), "optcg-market"))
        self.assertEqual(binder.latest_price(rows, "OP01-120")[:3], (1500.0, D(2026, 12, 3), "ebay-sold"))

    def test_graded_cards_use_their_grade(self):
        rows = prices() + [{"date": D(2026, 11, 30), "item_id": "OP01-121", "variant": "PSA 10",
                            "source": "ebay-sold", "price": 2100.0}]
        self.assertEqual(binder.latest_price(rows, "OP01-121", grade="PSA 10")[0], 2100.0)
        self.assertEqual(binder.latest_price(rows, "OP01-121")[0], 100.13)
        p = binder.latest_price(prices(), "OP01-121", grade="PSA 10")
        self.assertTrue(p[3])

    def test_sold_rows_count_as_realized(self):
        coll = collection() + [{"item_id": "OP01-060", "name": "Donquixote Doflamingo (060)", "qty": "1",
                                "cost_each": "0.30", "status": "sold", "sold_on": "2026-12-01", "sold_price": "0.50"}]
        v = binder.valuation(coll, prices(), TODAY)
        self.assertEqual((v["totals"]["realized"], v["totals"]["sold_rows"]), (0.2, 1))

    def test_stale_prices_are_noted(self):
        v = binder.valuation(collection(), prices(), D(2027, 1, 10))
        self.assertTrue(all(x["stale_days"] == 39 for x in v["rows"]))


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.d = os.path.join(self.tmp, "cards")
        os.makedirs(self.d)
        for f in ("collection.csv", "prices.csv"):
            shutil.copy(os.path.join(FX, f), os.path.join(self.d, f))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_value_top_list_export(self):
        code, out, _ = run(["--dir", self.d, "--today", "2026-12-02", "value"])
        self.assertEqual(code, 0)
        self.assertIn("cost \u00a51,520.30, value \u00a51,505.54, gain -\u00a514.76 (-1.0%)", out)
        self.assertIn("Not financial advice", out)
        code, out, _ = run(["--dir", self.d, "--json", "top", "2"])
        self.assertEqual([x["item_id"] for x in json.loads(out)], ["OP01-120", "sealed/op18-booster-box"])
        code, out, _ = run(["--dir", self.d, "--json", "top", "1", "--by", "gain"])
        self.assertEqual(json.loads(out)[0]["item_id"], "OP01-120")
        code, out, _ = run(["--dir", self.d, "list", "--status", "held"])
        self.assertIn("4 rows.", out)
        dest = os.path.join(self.tmp, "binder.csv")
        code, out, _ = run(["--dir", self.d, "--today", "2026-12-02", "export", "--csv", dest])
        rows = binder.read_csv(dest)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["value"], "100.13")


if __name__ == "__main__":
    unittest.main()
