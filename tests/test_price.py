import csv
import datetime
import io
import json
import os
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout, redirect_stderr

from _load import load, ROOT, FIX

prices = load("card-price", "prices")
prices.PAUSE = 0
prices.RETRY_WAIT = 0

HERE = os.path.join(FIX, "card-price")
D = datetime.date


def fixture(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return json.load(fh)


def fixture_get(calls):
    def get(url, headers=None):
        calls.append(url)
        path = os.path.join(HERE, prices.cache_key(url))
        if not os.path.isfile(path):
            raise prices.HttpError(404, url)
        with open(path, "rb") as fh:
            return fh.read()
    return get


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = prices.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def row(date, iid, usd, source="optcg-market", name="", jpy=""):
    return {"date": date, "item_id": iid, "name": name, "kind": "card", "variant": "parallel",
            "source": source, "price_usd": "" if usd is None else str(usd), "price_jpy": jpy}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "cards")
        os.makedirs(self.dir)
        self.csv = os.path.join(self.dir, "prices.csv")
        self.calls = []
        self._get = prices.http_get
        prices.http_get = fixture_get(self.calls)

    def tearDown(self):
        prices.http_get = self._get
        shutil.rmtree(self.tmp)

    def rows(self):
        with open(self.csv, encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))


class PickPrice(unittest.TestCase):
    def test_shanks_manga_first_then_parallel_then_regular(self):
        p = prices.pick_price(fixture("sets_card_OP01-120.json"))
        self.assertEqual((p["variant"], p["usd"]), ("manga", 1250.0))
        self.assertEqual(p["updated"], "2026-07-20")
        p = prices.pick_price(fixture("sets_card_OP01-120.json"), prefer="parallel")
        self.assertEqual((p["variant"], p["usd"]), ("parallel", 70.43))
        p = prices.pick_price(fixture("sets_card_OP01-120.json"), prefer="regular")
        self.assertEqual((p["variant"], p["usd"]), ("regular", 12.77))

    def test_yamato_parallel_beats_regular_unless_you_ask_for_regular(self):
        card = fixture("sets_card_OP01-121.json")
        p = prices.pick_price(card)
        self.assertEqual((p["variant"], p["usd"]), ("parallel", 100.13))
        p = prices.pick_price(card, prefer="regular")
        self.assertEqual((p["variant"], p["usd"]), ("regular", 30.05))

    def test_a_card_the_api_cannot_price_gives_no_row(self):
        card = fixture("sets_card_OP01-118.json")
        self.assertEqual(prices.pick_price(card)["usd"], None)
        self.assertIsNone(prices.row_for_card(card, D(2026, 12, 2)))

    def test_quick_trend_from_the_api_13_day_history(self):
        t = prices.quick_trend(fixture("sets_card_twoweeks_OP01-121.json"))
        self.assertEqual(t["variant"], "parallel")
        self.assertEqual(len(t["usd_days"]), 13)
        self.assertEqual((t["usd_days"][1], t["usd_days"][13]), (101.82, 103.07))
        self.assertAlmostEqual(t["change_13_vs_7"], 100 * (101.82 - 103.07) / 103.07)
        # a manga card whose 13-day history is flat
        t = prices.quick_trend(fixture("sets_card_twoweeks_OP01-120.json"))
        self.assertEqual(t["variant"], "manga")
        self.assertEqual(t["change_13_vs_7"], 0.0)


class Update(Base):
    def test_one_row_per_card_per_day(self):
        code, out, _ = run("update", "OP01-121", "OP01-060", "--dir", self.dir, "--today", "2026-12-02")
        self.assertEqual(code, 0)
        rows = self.rows()
        self.assertEqual([r["item_id"] for r in rows], ["OP01-121", "OP01-060"])
        self.assertEqual(rows[0], {"date": "2026-12-02", "item_id": "OP01-121", "name": "Yamato (Parallel)",
                                   "kind": "card", "variant": "parallel", "source": "optcg-market",
                                   "price_usd": "100.13", "price_jpy": ""})
        self.assertEqual(rows[1]["variant"], "parallel")
        self.assertEqual(rows[1]["price_usd"], "200.90")
        code, out, _ = run("update", "OP01-121", "--dir", self.dir, "--today", "2026-12-02")
        self.assertIn("already has today's row", out)
        self.assertEqual(len(self.rows()), 2)
        run("update", "OP01-121", "--dir", self.dir, "--today", "2026-12-03")
        self.assertEqual(len(self.rows()), 3)

    def test_ids_from_the_collection_and_the_watchlist(self):
        with open(os.path.join(self.dir, "collection.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["item_id", "name", "kind", "set", "variant", "qty", "cost_each", "bought_on",
                        "store", "grade", "status", "sold_on", "sold_price", "note"])
            w.writerow(["OP01-060", "Donquixote Doflamingo (060)", "card", "Romance Dawn", "parallel", "1",
                        "0.25", "2026-11-07", "", "", "held", "", "", ""])
            w.writerow(["OP01-121", "Yamato", "card", "", "", "1", "900", "", "", "", "sold",
                        "2026-11-30", "1100", ""])
            w.writerow(["sealed/op18-booster-box", "OP-18 Booster Box", "sealed", "", "", "2", "110", "",
                        "", "", "held", "", "", ""])
        with open(os.path.join(self.dir, "watchlist.txt"), "w") as fh:
            fh.write("# cards I want\nOP01-120   # Shanks SEC manga\n\nOP01-060\nsealed/x\n")
        ids = prices.tracked_ids(self.dir)
        self.assertEqual(ids, [("OP01-060", "parallel"), ("OP01-120", None), ("sealed/x", None)])
        res = prices.do_update(self.dir, ids, D(2026, 12, 2))
        self.assertEqual([(r["item_id"], r["variant"], r["price_usd"]) for r in res["added"]],
                         [("OP01-060", "parallel", "200.90"), ("OP01-120", "manga", "1250.00")])
        self.assertEqual(res["skipped"], [("sealed/x", "sealed: add its price with `add`")])

    def test_unknown_ids_fail_alone_and_a_429_keeps_what_was_fetched(self):
        res = prices.do_update(self.dir, [("OP99-999", None), ("OP01-118", None), ("OP01-121", None)],
                               D(2026, 12, 2))
        self.assertEqual([i for i, _ in res["failed"]], ["OP99-999", "OP01-118"])
        self.assertEqual(len(res["added"]), 1)
        good = fixture_get(self.calls)

        def then_blocked(url, headers=None):
            if url.endswith("OP01-120/"):
                raise prices.HttpError(429, url)
            return good(url)
        prices.http_get = then_blocked
        with self.assertRaises(prices.PriceError) as ctx:
            prices.do_update(self.dir, [("OP01-060", None), ("OP01-120", None)], D(2026, 12, 3))
        self.assertIn("Stopping", str(ctx.exception))
        self.assertEqual([r["item_id"] for r in self.rows()], ["OP01-121", "OP01-060"])

    def test_the_cache_is_reused_within_the_update_window(self):
        prices.do_update(self.dir, [("OP01-121", None)], D(2026, 12, 2))
        prices.do_update(self.dir, [("OP01-121", None)], D(2026, 12, 3))
        self.assertEqual(len(self.calls), 1)
        path = os.path.join(self.dir, "cache", "optcg", "sets_card_OP01-121.json")
        old = os.path.getmtime(path) - 7 * prices.HOUR
        os.utime(path, (old, old))
        prices.do_update(self.dir, [("OP01-121", None)], D(2026, 12, 4))
        self.assertEqual(len(self.calls), 2)


class Manual(Base):
    def test_add_a_sealed_sold_price(self):
        code, out, _ = run("add", "sealed/op18-booster-box", "77.52", "--name", "OP-18 Booster Box",
                           "--source", "ebay-sold", "--dir", self.dir, "--today", "2026-12-02")
        self.assertEqual(code, 0)
        self.assertEqual(self.rows()[0], {"date": "2026-12-02", "item_id": "sealed/op18-booster-box",
                                          "name": "OP-18 Booster Box", "kind": "sealed",
                                          "variant": "", "source": "ebay-sold", "price_usd": "77.52",
                                          "price_jpy": ""})
        run("add", "sealed/op18-booster-box", "80", "--date", "2026-12-01", "--dir", self.dir)
        self.assertEqual(self.rows()[1]["name"], "OP-18 Booster Box")

    def test_add_a_jpy_price_lands_in_price_jpy(self):
        code, out, _ = run("add", "OP01-121", "--jpy", "15000", "--name", "Yamato (Parallel)",
                           "--source", "mercari-sold", "--dir", self.dir, "--today", "2026-12-02")
        self.assertEqual(code, 0)
        self.assertEqual(self.rows()[0], {"date": "2026-12-02", "item_id": "OP01-121",
                                          "name": "Yamato (Parallel)", "kind": "card",
                                          "variant": "", "source": "mercari-sold",
                                          "price_usd": "", "price_jpy": "15000"})
        code, _, err = run("add", "OP01-121", "--jpy", "0", "--dir", self.dir)
        self.assertEqual(code, 1)
        self.assertIn("--jpy must be above 0", err)

    def test_add_checks_its_input(self):
        for args, msg in ((["op18-booster-box", "70", "--kind", "sealed"], "sealed/<slug>"),
                          (["sealed/x", "0"], "above 0"),
                          (["sealed/x", "5", "--source", "a,b"], "one word")):
            code, _, err = run("add", *(args + ["--dir", self.dir]))
            self.assertEqual(code, 1, args)
            self.assertIn(msg, err)


class History(unittest.TestCase):
    ROWS = [row("2026-11-01", "a", 100), row("2026-11-20", "a", 80), row("2026-11-25", "a", 90),
            row("2026-11-25", "a", 110, source="ebay-sold"), row("2026-11-26", "a", None),
            row("2026-12-02", "a", 120), row("2026-11-25", "b", 10), row("2026-12-02", "b", 9),
            row("2026-12-01", "c", 3)]

    def test_series_currency_is_jpy_only_when_the_item_has_yen_rows(self):
        self.assertEqual(prices.series_currency(self.ROWS, "a"), "usd")
        self.assertEqual(prices.series_currency(self.ROWS, "b"), "usd")
        yen = self.ROWS + [row("2026-12-02", "a", None, jpy="15000")]
        self.assertEqual(prices.series_currency(yen, "a"), "jpy")
        self.assertEqual(prices.series_currency(yen, "b"), "usd")

    def test_yen_rows_win_over_usd_rows_for_the_same_item(self):
        yen = [row("2026-11-01", "x", 100), row("2026-11-20", "x", 80, jpy="15000"),
               row("2026-12-02", "x", 120, jpy="18000")]
        self.assertEqual(prices.series(yen, "x"), [("2026-11-20", 15000.0), ("2026-12-02", 18000.0)])
        self.assertEqual(prices.series(self.ROWS, "a"), [("2026-11-01", 100.0), ("2026-11-20", 80.0),
                                                         ("2026-11-25", 100.0), ("2026-12-02", 120.0)])

    def test_series_averages_a_day_and_skips_priceless_rows(self):
        pts = prices.series(self.ROWS, "a")
        self.assertEqual(pts, [("2026-11-01", 100.0), ("2026-11-20", 80.0), ("2026-11-25", 100.0),
                               ("2026-12-02", 120.0)])
        self.assertEqual(prices.series(self.ROWS, "a", source="ebay-sold"), [("2026-11-25", 110.0)])
        self.assertEqual(prices.series(self.ROWS, "a", days=10, today=D(2026, 12, 2))[0][0], "2026-11-25")
        self.assertEqual(prices.series(self.ROWS, "a", today=D(2026, 11, 30))[-1][0], "2026-11-25")

    def test_stats_and_sparkline(self):
        st = prices.stats(prices.series(self.ROWS, "a"))
        self.assertEqual((st["first"], st["last"], st["high"], st["low"]), (100.0, 120.0, 120.0, 80.0))
        self.assertAlmostEqual(st["change_pct"], 20.0)
        self.assertEqual(st["off_high_pct"], 0.0)
        self.assertEqual(prices.sparkline([1, 2, 3, 4, 5, 6, 7, 8]), prices.SPARKS)
        self.assertEqual(prices.sparkline([5, 5, 5]), prices.SPARKS[3] * 3)
        self.assertEqual(prices.sparkline([]), "")

    def test_movers_compare_against_the_price_days_ago(self):
        found, short = prices.movers(self.ROWS, 7, D(2026, 12, 2))
        self.assertEqual([(m["item_id"], round(m["change_pct"], 1)) for m in found],
                         [("a", 20.0), ("b", -10.0)])
        self.assertEqual(found[0]["from_date"], "2026-11-25")
        self.assertEqual(short, ["c"])
        found, short = prices.movers(self.ROWS, 8, D(2026, 12, 2))
        self.assertEqual([(m["item_id"], round(m["change_pct"], 1)) for m in found], [("a", 50.0)])
        self.assertEqual(found[0]["from_date"], "2026-11-20")
        self.assertEqual(short, ["b", "c"])
        found, _ = prices.movers(self.ROWS, 7, D(2026, 12, 2), min_price=50)
        self.assertEqual([m["item_id"] for m in found], ["a"])


class Chart(unittest.TestCase):
    def test_nice_ticks_cover_the_range_in_round_steps(self):
        self.assertEqual(prices.nice_ticks(140.45, 527.97), [100, 200, 300, 400, 500, 600])
        self.assertEqual(prices.nice_ticks(0.13, 0.22), [0.1, 0.15, 0.2, 0.25])
        t = prices.nice_ticks(50, 50)
        self.assertLess(t[0], 50)
        self.assertGreater(t[-1], 50)

    def test_the_svg_is_well_formed_with_axes_and_one_line(self):
        pts = [("2026-10-01", 527.97), ("2026-11-02", 294.94), ("2026-12-02", 140.45)]
        svg = prices.svg_chart(pts, title="OP-18 Booster Box & more")
        root = ET.fromstring(svg)
        ns = "{http://www.w3.org/2000/svg}"
        texts = [t.text for t in root.iter(ns + "text")]
        self.assertIn("OP-18 Booster Box & more", texts)
        for label in ("\u00a5100", "\u00a5600", "2026-10-01", "2026-11-02", "2026-12-02", "\u00a5140.45"):
            self.assertIn(label, texts)
        paths = list(root.iter(ns + "path"))
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0].get("d").count("L"), 2)
        self.assertEqual(len(list(root.iter(ns + "circle"))), 3)

    def test_one_point_is_not_a_chart(self):
        with self.assertRaises(prices.PriceError):
            prices.svg_chart([("2026-12-02", 1.0)])


class Commands(Base):
    def test_show_with_short_history_adds_the_quick_trend(self):
        run("update", "OP01-121", "--dir", self.dir, "--today", "2026-12-02")
        code, out, _ = run("show", "OP01-121", "--dir", self.dir, "--today", "2026-12-02")
        self.assertEqual(code, 0)
        self.assertIn("Yamato (Parallel)", out)
        self.assertIn("$100.13", out)
        self.assertIn("optcg-market", out)
        self.assertIn("13-day vs 7-day ago: -1.2% (falling)", out)
        code, out, _ = run("show", "OP01-121", "--dir", self.dir, "--no-fetch", "--json")
        self.assertIsNone(json.loads(out)["quick_trend"])

    def test_chart_and_movers_from_the_csv(self):
        for args in (("sealed/op18-booster-box", "527.97", "--date", "2026-10-01"),
                     ("sealed/op18-booster-box", "140.45", "--date", "2026-12-02")):
            run("add", *(args + ("--name", "OP-18 Booster Box", "--source",
                                 "optcg-market", "--dir", self.dir)))
        out_svg = os.path.join(self.tmp, "c.svg")
        code, out, _ = run("chart", "sealed/op18-booster-box", "--svg", out_svg, "--dir", self.dir,
                           "--today", "2026-12-02")
        self.assertEqual(code, 0)
        self.assertIn("2 points", out)
        ET.parse(out_svg)
        code, out, _ = run("movers", "--days", "30", "--dir", self.dir, "--today", "2026-12-02", "--json")
        m = json.loads(out)["movers"][0]
        self.assertEqual(m["item_id"], "sealed/op18-booster-box")
        self.assertAlmostEqual(m["change_pct"], 100 * (140.45 - 527.97) / 527.97)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
