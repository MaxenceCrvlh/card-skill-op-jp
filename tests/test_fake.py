import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from _load import load, ROOT, FIX

fake = load("card-fake", "fakecheck")

F = os.path.join(FIX, "card-fake")


def fixture(name):
    with open(os.path.join(F, name), encoding="utf-8") as fh:
        return json.load(fh)


SET_ROWS = fixture("sets_OP-01.json")
SET = fake.set_doc_from_rows("OP-01", "Romance Dawn", SET_ROWS)
SETS = fixture("allSets.json")
CARD = fixture("sets_card_OP01-121.json")
ROUTES = {
    "https://optcgapi.com/api/allSets/": SETS,
    "https://optcgapi.com/api/sets/OP-01/": SET_ROWS,
    "https://optcgapi.com/api/sets/card/OP01-121/": CARD,
    "https://optcgapi.com/api/sets/card/OP01-120/": fixture("sets_card_OP01-120.json"),
}


class FakeNet(object):
    """Stands in for fakecheck.http_get: serves the fixtures, counts calls."""

    def __init__(self, routes=None, status=None):
        self.routes = routes if routes is not None else ROUTES
        self.status = status
        self.calls = []

    def __call__(self, url, headers=None):
        self.calls.append(url)
        if self.status in (403, 429):
            raise fake.Blocked("optcgapi.com answered %d" % self.status)
        if url not in self.routes:
            raise fake.NotFound("not found: %s" % url)
        return json.dumps(self.routes[url]).encode("utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "cards")
        self.real = fake.http_get
        self.net = FakeNet()
        fake.http_get = self.net

    def tearDown(self):
        fake.http_get = self.real
        shutil.rmtree(self.tmp)

    def codes(self, res):
        return [f["code"] for f in res["flags"]]


class Numbers(unittest.TestCase):
    def test_parse(self):
        p = fake.parse_number("121/121")
        self.assertEqual((p["prefix"], p["n"], p["d"]), ("", 121, 121))
        self.assertEqual(fake.parse_number("#121")["n"], 121)
        self.assertEqual(fake.parse_number("121 / 121")["d"], 121)
        full = fake.parse_number("OP01-121")
        self.assertEqual((full["prefix"], full["n"]), ("OP01", 121))
        self.assertEqual(fake.parse_number("009/121")["n"], 9)
        with self.assertRaises(fake.FakeError):
            fake.parse_number("yamato")

    def test_find_number_in_a_title(self):
        self.assertEqual(fake.find_number("Yamato 121/121 Romance Dawn"), "121/121")
        self.assertEqual(fake.find_number("Zoro 025/121 Romance Dawn"), "025/121")
        self.assertIsNone(fake.find_number("Shanks OP01-120 Romance Dawn 2026"))

    def test_yamato_121_is_a_valid_secret_rare(self):
        res = fake.judge_number(fake.parse_number("121"), SET, "Yamato")
        self.assertEqual(res["status"], "valid")
        self.assertEqual(res["card"]["name"], "Yamato (Parallel)")  # the last printing row at that number
        self.assertIs(res["name_match"], True)
        self.assertEqual(res["flags"], [])
        self.assertEqual((res["official"], res["total"]), (121, 154))

    def test_a_full_card_code_is_valid_too(self):
        res = fake.judge_number(fake.parse_number("OP01-121"), SET, "Yamato")
        self.assertEqual(res["status"], "valid")
        self.assertEqual(res["card"]["id"], "OP01-121")
        self.assertIs(res["name_match"], True)

    def test_above_the_card_count_is_impossible(self):
        res = fake.judge_number(fake.parse_number("122/121"), SET)
        self.assertEqual(res["status"], "impossible")
        self.assertEqual(res["flags"][0]["weight"], 40)
        self.assertIn("cannot exist", res["flags"][0]["reason"])
        self.assertEqual(fake.judge_number(fake.parse_number("000"), SET)["status"], "impossible")

    def test_a_code_from_another_set_is_not_in_this_set(self):
        res = fake.judge_number(fake.parse_number("EB01-001"), SET)
        self.assertEqual(res["status"], "not-in-set")
        self.assertIn("does not belong to", res["flags"][0]["reason"])
        self.assertIn("OP-01", res["flags"][0]["reason"])

    def test_wrong_name_at_that_number(self):
        res = fake.judge_number(fake.parse_number("121"), SET, "Shanks")
        self.assertIs(res["name_match"], False)
        self.assertIn("is Yamato (Parallel), not Shanks", res["flags"][0]["reason"])
        for ok in ("YAMATO", "Yamato (Parallel)", "Yamato SEC"):
            self.assertIs(fake.judge_number(fake.parse_number("121"), SET, ok)["name_match"], True, ok)


class Network(Base):
    def test_check_number_fetches_once_then_uses_the_cache(self):
        res = fake.check_number("121", "OP-01", "Yamato", self.dir)
        self.assertEqual(res["card"]["rarity"], "SEC")
        self.assertEqual(res["card"]["market"], {"price": 100.13, "variant": "parallel",
                                                 "updated": "2026-12-16", "source": "optcg-market"})
        self.assertEqual(len(self.net.calls), 3)   # allSets + the set + the card's printings
        self.assertTrue(os.path.exists(os.path.join(
            self.dir, "cache", fake.cache_name("https://optcgapi.com/api/sets/OP-01/"))))
        fake.check_number("121", "OP-01", "Yamato", self.dir)
        self.assertEqual(len(self.net.calls), 3)

    def test_set_by_name(self):
        res = fake.check_number("121", "Romance Dawn", None, self.dir, with_card=False)
        self.assertEqual(res["set_id"], "OP-01")
        self.assertIn("https://optcgapi.com/api/allSets/", self.net.calls)
        with self.assertRaises(fake.FakeError) as ctx:
            fake.resolve_set("Booster", self.dir)
        self.assertIn("matches", str(ctx.exception))
        with self.assertRaises(fake.FakeError):
            fake.resolve_set("Not A Real Set", self.dir)

    def test_a_block_stops_the_run_without_retrying(self):
        fake.http_get = net = FakeNet(status=429)
        with self.assertRaises(fake.Blocked):
            fake.check_number("121", "OP-01", None, self.dir)
        self.assertEqual(len(net.calls), 1)

    def test_user_agent_and_timeout(self):
        self.assertIn("card-skill-op/1.0", fake.UA)
        self.assertEqual(fake.TIMEOUT, 20)


class Listings(Base):
    def test_the_scam_listing_scores_high(self):
        res = fake.run_listing(fixture("listing-scam.json"), self.dir)
        self.assertEqual(res["score"], 100)
        self.assertEqual(res["band"], "high")
        for code in ("price", "payment", "contact", "seller", "new account", "new seller, big item"):
            self.assertIn(code, self.codes(res))
        price = [f for f in res["flags"] if f["code"] == "price"][0]
        self.assertEqual(price["weight"], 45)
        self.assertIn("13% of the \u00a51,532.80 market", price["reason"])
        pay = [f for f in res["flags"] if f["code"] == "payment"][0]
        self.assertIn('"zelle", "friends and family"', pay["reason"])
        self.assertEqual(fake.base_name(res["number_check"]["card"]["name"]), "Shanks")

    def test_the_clean_listing_scores_low_but_promises_nothing(self):
        res = fake.run_listing(fixture("listing-clean.json"), self.dir, offline=True)
        self.assertEqual(res["score"], 0)
        self.assertEqual(res["band"], "low")
        self.assertEqual(self.net.calls, [])
        text = fake.listing_report(res)
        self.assertIn("not a guarantee", text)
        self.assertIn("never Friends & Family", text)

    def test_price_thresholds(self):
        def w(price):
            res = fake.score_listing({"title": "x", "price": price, "market": 100, "seller_feedback": 500})
            return sum(f["weight"] for f in res["flags"] if f["code"] == "price")
        self.assertEqual([w(25), w(45), w(60), w(80), w(90)], [45, 35, 20, 8, 0])
        res = fake.score_listing({"title": "x", "price": 50})
        self.assertTrue(any("no market price" in n for n in res["notes"]))

    def test_fake_words_and_negation(self):
        res = fake.score_listing({"title": "Shanks proxy orica custom gold metal card", "seller_feedback": 500})
        for code in ("proxy", "orica", "custom", "metal/gold"):
            self.assertIn(code, self.codes(res))
        res = fake.score_listing({"title": "Yamato", "text": "100% authentic, not a proxy, no fakes",
                                  "seller_feedback": 500})
        self.assertNotIn("proxy", self.codes(res))
        self.assertNotIn("fake word", self.codes(res))
        self.assertTrue(any("proxy" in n for n in res["notes"]))
        res = fake.score_listing({"title": "Yamato (not original)", "seller_feedback": 500})
        self.assertIn("not official", self.codes(res))

    def test_sealed_signs_and_overseas(self):
        res = fake.score_listing(fixture("listing-sealed.json"))
        for code in ("no shrink", "overseas", "unsearched", "price"):
            self.assertIn(code, self.codes(res))
        jp = dict(fixture("listing-sealed.json"), title="OP-18 booster box Japanese", ships_from="Japan")
        self.assertNotIn("overseas", self.codes(fake.score_listing(jp)))
        home = dict(fixture("listing-sealed.json"), ships_from="United States")
        self.assertNotIn("overseas", self.codes(fake.score_listing(home)))
        res = fake.score_listing({"title": "Booster box resealed, weighed packs", "seller_feedback": 500})
        self.assertIn("resealed", self.codes(res))
        self.assertIn("weighed", self.codes(res))

    def test_home_country_comes_from_config(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "config.json"), "w") as fh:
            json.dump({"fake": {"home_country": "Hong Kong"}}, fh)
        res = fake.run_listing(fixture("listing-sealed.json"), self.dir, offline=True)
        self.assertNotIn("overseas", self.codes(res))

    def test_stock_photos_and_graded_without_cert(self):
        res = fake.score_listing({"title": "Yamato", "stock_photo": True, "seller_feedback": 500})
        self.assertIn("photos", self.codes(res))
        res = fake.score_listing({"title": "Yamato PSA 10", "seller_feedback": 500})
        self.assertIn("graded", self.codes(res))
        res = fake.score_listing({"title": "Yamato PSA 10", "cert": "123456789", "seller_feedback": 500})
        self.assertNotIn("graded", self.codes(res))
        res = fake.score_listing({"title": "Yamato raw, not graded", "seller_feedback": 500})
        self.assertNotIn("graded", self.codes(res))

    def test_seller_age_from_a_join_date(self):
        res = fake.score_listing({"title": "x", "seller_feedback": 500, "seller_since": "2026-11-20"},
                                 today="2026-12-02")
        self.assertIn("12 days old", " ".join(f["reason"] for f in res["flags"]))

    def test_impossible_number_feeds_the_score(self):
        L = {"title": "Yamato 999/121 Romance Dawn", "set": "OP-01", "seller_feedback": 500}
        res = fake.run_listing(L, self.dir)
        self.assertIn("number", self.codes(res))
        self.assertEqual(res["number_check"]["status"], "impossible")

    def test_market_from_card_price_csv_first(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "prices.csv"), "w") as fh:
            fh.write("date,item_id,name,kind,variant,source,price_usd,price_eur\n"
                     "2026-11-30,OP01-120,Shanks,card,manga,optcg-market,1450.00,\n"
                     "2026-12-01,OP01-120,Shanks,card,manga,optcg-market,1500.00,\n")
        res = fake.run_listing(fixture("listing-scam.json"), self.dir)
        self.assertEqual(res["market"], 1500.0)


class Cli(Base):
    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = fake.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_number_command(self):
        code, out, _ = self.run_cli(["--dir", self.dir, "number", "121", "--set", "OP-01", "--name", "Yamato"])
        self.assertEqual(code, 0)
        self.assertIn("121: VALID", out)
        self.assertIn("Yamato (Parallel) (SEC, OP01-121)", out)
        self.assertIn("Market price, parallel printing (optcg-market): \u00a5100.13", out)
        code, out, _ = self.run_cli(["--dir", self.dir, "number", "122", "--set", "OP-01"])
        self.assertEqual(code, 1)
        self.assertIn("IMPOSSIBLE", out)

    def test_listing_command_file_and_flags(self):
        code, out, _ = self.run_cli(["--dir", self.dir, "listing", os.path.join(F, "listing-scam.json")])
        self.assertEqual(code, 0)
        self.assertIn("Risk 100/100: HIGH", out)
        code, out, _ = self.run_cli(["--dir", self.dir, "--json", "listing", "--title", "Yamato OP01-121",
                                     "--price", "95", "--market", "100.13", "--seller-feedback", "300",
                                     "--offline"])
        self.assertEqual(json.loads(out)["score"], 0)
        code, _, err = self.run_cli(["--dir", self.dir, "listing"])
        self.assertEqual(code, 1)
        self.assertIn("--title", err)


if __name__ == "__main__":
    unittest.main()
