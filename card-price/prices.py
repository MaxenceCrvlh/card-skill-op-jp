#!/usr/bin/env python3
"""Price Tracker for card-price: charts every card's price. Standard library only.

    python3 prices.py update                        # every card in cards/collection.csv + cards/watchlist.txt
    python3 prices.py update OP01-060 OP07-079      # just these One Piece card ids
    python3 prices.py add sealed/op18-booster-box 77.52 --name "OP-18 Booster Box" \\
        --kind sealed --source user
    python3 prices.py show OP01-060                  # history, a text sparkline, the quick trend
    python3 prices.py chart OP01-060 --svg doflamingo.svg
    python3 prices.py movers --days 7               # biggest % changes over a week

Common flags: --dir DIR (the data folder, default cards), --today YYYY-MM-DD
(pretend it is this day), --json (machine output).

cards/prices.csv, one row per item per day per source:
    date,item_id,name,kind,variant,source,price_usd,price_jpy
  kind      card (an OPTCG card id like OP01-060) or sealed (sealed/<slug>)
  variant   the printing priced: manga, parallel or regular
  source    optcg-market   OPTCG API market price (USD, TCGplayer market)
            ebay-sold, tcgplayer-sold, user, ...   rows you add yourself
  price_jpy stays empty on `update` rows: the free APIs give USD only; add
            yen prices yourself with `add --jpy` (Mercari sold, suruga-ya, card shops)

update: fetches https://optcgapi.com/api/sets/card/{id}/ for each card, which
returns one row per printing of that card; it takes the market price of the
manga variant if there is one, else parallel, else regular (a variant in
collection.csv or watchlist.txt wins). It skips a card that already has
today's OPTCG row, so running it twice a day adds nothing. The API refreshes
prices daily (date_scraped on every row); the tool reuses a fetched card for
up to 6 hours.

watchlist.txt: one card id per line (OP01-060), an optional variant after it
(manga | parallel | regular), # for comments. Sealed items (sealed/...) are
skipped by update: no free API prices sealed product, so add those with
`add` from sold listings you read.

show / chart / movers use the USD prices. Several rows for one item on one
day (three sold listings, say) are averaged into one point. With less than 7
days of history, show also prints the API's own 13-day price history as a
quick trend (https://optcgapi.com/api/sets/card/twoweeks/{id}/).

Prices are what recent sales averaged. They are not what you net after fees
and postage, and they do not predict tomorrow's price. Not financial advice.

Network: every call goes through http_get() (User-Agent card-skill-op/1.0,
20 s timeout). On 403 or 429 the tool stops: no retries, no other user agents.
"""

import argparse
import csv
import datetime
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://optcgapi.com/api"
UA = "card-skill-op/1.0 (+https://github.com/MaxenceCrvlh/card-skill-op)"
TIMEOUT = 20
PAUSE = 0.3
RETRY_WAIT = 2.0   # one retry when the API answers 5xx
HOUR = 3600
PRICE_TTL = 24 * HOUR     # show: a cached card is fine for a day
UPDATE_TTL = 6 * HOUR     # update: we want today's price

HEADER = ["date", "item_id", "name", "kind", "variant", "source", "price_usd", "price_jpy"]
VARIANT_ORDER = ("manga", "parallel", "regular")
API_SOURCES = ("optcg-market",)
SPARKS = u"▁▂▃▄▅▆▇█"


class PriceError(Exception):
    pass


class NotFound(PriceError):
    pass


class HttpError(Exception):
    def __init__(self, code, url, reason=""):
        if code:
            msg = "HTTP %s for %s" % (code, url)
        else:
            msg = "could not reach %s: %s" % (url, reason)
        Exception.__init__(self, msg)
        self.code = code
        self.url = url


# ---------------------------------------------------------------- network

def http_get(url, headers=None):
    """The one network call in this tool. GET url, return the body as bytes."""
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise HttpError(exc.code, url)
    except (urllib.error.URLError, OSError) as exc:
        raise HttpError(0, url, getattr(exc, "reason", exc))


_last_call = [0.0]


def cache_key(url):
    """optcgapi.com/api/sets/card/OP01-060/ -> sets_card_OP01-060.json (the same in every card tool)."""
    p = urllib.parse.urlparse(url)
    raw = p.path.replace("/api/", "", 1)
    if p.query:
        raw += "_" + urllib.parse.unquote(p.query)
    return re.sub(r"[^A-Za-z0-9.=-]+", "_", raw).strip("_") + ".json"


def _get_once_more(url):
    """http_get, with ONE more try after RETRY_WAIT seconds when the API is briefly down
    (5xx or no connection). Never for 403/429/404."""
    try:
        return http_get(url)
    except HttpError as exc:
        if exc.code and exc.code < 500:
            raise
        time.sleep(RETRY_WAIT)
        return http_get(url)


def fetch_json(url, cache_dir=None, ttl=PRICE_TTL, refresh=False):
    """GET JSON through the cache. Stops on 403/429; NotFound on 404."""
    path = os.path.join(cache_dir, "optcg", cache_key(url)) if cache_dir else None
    have = path and os.path.isfile(path)
    if have and not refresh and time.time() - os.path.getmtime(path) < ttl:
        with open(path, "rb") as fh:
            return json.loads(fh.read().decode("utf-8"))
    gap = time.time() - _last_call[0]
    if gap < PAUSE:
        time.sleep(PAUSE - gap)
    _last_call[0] = time.time()
    try:
        body = _get_once_more(url)
    except HttpError as exc:
        if exc.code in (403, 429):
            raise PriceError("OPTCG API answered %s for %s. Stopping here (no retries around a "
                             "block). Wait a while and run it again." % (exc.code, url))
        if exc.code == 404:
            raise NotFound("OPTCG API has no card at %s (404). Check the id." % url)
        raise PriceError("OPTCG API did not answer (%s). Try again later." % exc)
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        raise PriceError("OPTCG API sent something that is not JSON for %s" % url)
    if path:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(body)
    return data


def card_url(card_id):
    return "%s/sets/card/%s/" % (API, urllib.parse.quote(card_id))


def trend_url(card_id):
    return "%s/sets/card/twoweeks/%s/" % (API, urllib.parse.quote(card_id))


# ---------------------------------------------------------------- prices from a card

def variant_of(row):
    """The printing a returned row is: manga, parallel or regular. Pure."""
    name = (row.get("card_name") or "").lower()
    if "manga" in name:
        return "manga"
    if "parallel" in name:
        return "parallel"
    return "regular"


def pick_price(rows, prefer=None):
    """{"variant", "usd", "updated", "row"} for one card's OPTCG rows (a list, one per
    printing). The preferred variant wins, else the VARIANT_ORDER. Pure."""
    have = {}
    for r in rows or []:
        v = variant_of(r)
        if r.get("market_price") is not None:
            have[v] = r
    variant = None
    for k in ([prefer] if prefer else []) + list(VARIANT_ORDER) + sorted(have):
        if k in have:
            variant = k
            break
    row = have.get(variant)
    return {"variant": variant or "", "usd": float(row["market_price"]) if row else None,
            "updated": (row.get("date_scraped") or "")[:10] if row else "", "row": row}


def row_for_card(rows, today, prefer=None):
    """One prices.csv row for a card's OPTCG rows, or None if it has no price."""
    p = pick_price(rows, prefer)
    if p["usd"] is None:
        return None
    row = p["row"]
    return {"date": today.isoformat(), "item_id": row.get("card_set_id"),
            "name": row.get("card_name") or "", "kind": "card", "variant": p["variant"],
            "source": "optcg-market", "price_usd": "%.2f" % p["usd"], "price_jpy": ""}


def quick_trend(rows):
    """The API's own 13-day market-price history for the preferred printing:
    a trend before you have your own history. Pure."""
    p = pick_price(rows)
    out = {"usd_days": {}, "variant": p["variant"], "change_13_vs_7": None}
    for r in rows or []:
        if variant_of(r) != p["variant"]:
            continue
        for k, v in r.items():
            m = re.match(r"Day(\d+)_Market_Price$", k)
            if m and v is not None:
                out["usd_days"][int(m.group(1))] = float(v)
    days = sorted(out["usd_days"])
    if len(days) >= 8:
        d7, d13 = out["usd_days"][min(days)], out["usd_days"][max(days)]
        if d13:
            out["change_13_vs_7"] = 100.0 * (d7 - d13) / d13
    return out


# ---------------------------------------------------------------- files

def parse_date(text, what="date"):
    try:
        return datetime.date.fromisoformat(str(text).strip()[:10])
    except ValueError:
        raise PriceError("%s must look like YYYY-MM-DD, got %r" % (what, text))


def read_rows(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [dict((k, (v or "").strip()) for k, v in r.items() if k) for r in csv.DictReader(fh)]


def append_rows(path, rows):
    if not rows:
        return
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    new = not os.path.isfile(path) or os.path.getsize(path) == 0
    with open(path, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER, extrasaction="ignore")
        if new:
            w.writeheader()
        for r in rows:
            w.writerow(r)


def tracked_ids(data_dir):
    """[(item_id, preferred_variant)] from collection.csv (cards not sold) and watchlist.txt."""
    out, seen = [], set()
    for r in read_rows(os.path.join(data_dir, "collection.csv")):
        iid = r.get("item_id", "")
        if not iid or iid.startswith("sealed/") or r.get("kind", "card") not in ("", "card"):
            continue
        if r.get("status") == "sold":
            continue
        if iid not in seen:
            seen.add(iid)
            v = r.get("variant", "")
            out.append((iid, v if v in VARIANT_ORDER else None))
    wl = os.path.join(data_dir, "watchlist.txt")
    if os.path.isfile(wl):
        with open(wl, encoding="utf-8") as fh:
            for line in fh:
                parts = line.split("#", 1)[0].split()
                if not parts or parts[0] in seen:
                    continue
                seen.add(parts[0])
                out.append((parts[0], parts[1] if len(parts) > 1 else None))
    return out


# ---------------------------------------------------------------- series

def _num(text):
    try:
        return float(text) if text not in (None, "") else None
    except ValueError:
        return None


def series_currency(rows, item_id):
    """"jpy" when the item has yen rows (JP market), else "usd" (OPTCG reference). Pure."""
    return "jpy" if any(r.get("item_id") == item_id and _num(r.get("price_jpy")) for r in rows) else "usd"


def series(rows, item_id, source=None, days=None, today=None):
    """[(date, amount)] one point per day (several rows on a day are averaged).
    Yen rows win when the item has any: the JP market is the primary one here. Pure."""
    col = "price_jpy" if series_currency(rows, item_id) == "jpy" else "price_usd"
    by_day = {}
    for r in rows:
        if r.get("item_id") != item_id or (source and r.get("source") != source):
            continue
        usd = _num(r.get(col))
        if usd is None:
            continue
        by_day.setdefault(r["date"], []).append(usd)
    pts = sorted((d, sum(v) / len(v)) for d, v in by_day.items())
    if today is not None:
        pts = [p for p in pts if p[0] <= today.isoformat()]
    if days and pts:
        end = parse_date(pts[-1][0]) if today is None else today
        start = (end - datetime.timedelta(days=days)).isoformat()
        pts = [p for p in pts if p[0] >= start]
    return pts


def sparkline(values):
    if not values:
        return ""
    lo, hi = min(values), max(values)
    if hi == lo:
        return SPARKS[3] * len(values)
    return "".join(SPARKS[int(round((v - lo) / (hi - lo) * (len(SPARKS) - 1)))] for v in values)


def stats(pts):
    vals = [v for _, v in pts]
    if not vals:
        return {}
    hi = max(vals)
    out = {"first": vals[0], "last": vals[-1], "high": hi, "low": min(vals), "points": len(vals),
           "from": pts[0][0], "to": pts[-1][0],
           "high_on": [d for d, v in pts if v == hi][-1],
           "change_pct": 100.0 * (vals[-1] - vals[0]) / vals[0] if vals[0] else None,
           "off_high_pct": 100.0 * (vals[-1] - hi) / hi if hi else None}
    return out


def movers(rows, days, today, top=10, min_price=0.0):
    """Biggest % changes: latest price on or before today vs the last price on or
    before today - days. Items without a price that old are left out. Pure."""
    target = (today - datetime.timedelta(days=days)).isoformat()
    names, out, short = {}, [], []
    for r in rows:
        names.setdefault(r.get("item_id"), r.get("name") or "")
    for iid in sorted(k for k in names if k):
        pts = series(rows, iid, today=today)
        if not pts:
            continue
        before = [p for p in pts if p[0] <= target]
        if not before:
            short.append(iid)
            continue
        base, last = before[-1], pts[-1]
        if last[0] == base[0] or not base[1] or last[1] < min_price:
            continue
        pct = 100.0 * (last[1] - base[1]) / base[1]
        out.append({"item_id": iid, "name": names[iid], "from_date": base[0], "from": base[1],
                    "to_date": last[0], "to": last[1], "change_pct": pct})
    out.sort(key=lambda m: -abs(m["change_pct"]))
    return out[:top] if top else out, short


# ---------------------------------------------------------------- the SVG chart

def nice_ticks(lo, hi, n=5):
    """Round axis values that cover lo..hi."""
    if hi == lo:
        pad = abs(hi) * 0.1 or 1.0
        lo, hi = lo - pad, hi + pad
    raw = (hi - lo) / max(1, n - 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = mag * 10
    for m in (1, 2, 5, 10):
        if m * mag >= raw:
            step = m * mag
            break
    start = math.floor(lo / step) * step
    ticks, v = [], start
    while v < hi + step * 0.999:
        ticks.append(round(v, 10))
        v += step
    return ticks


def _esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def money(v, cur="jpy"):
    return ("\u00a5" if cur == "jpy" else "$") + "{:,.2f}".format(v)


def _label(v, cur="\u00a5"):
    sym = "\u00a5" if cur == "\u00a5" else "$"
    if v >= 1000:
        return sym + "{:,.0f}".format(v)
    if v >= 10:
        return sym + ("%.0f" % v if v == int(v) else "%.1f" % v)
    return sym + "%.2f" % v


def svg_chart(pts, title="", width=720, height=360, cur="\u00a5"):
    """A line chart as an SVG string: y axis in USD, dates along the bottom. Pure."""
    if len(pts) < 2:
        raise PriceError("a chart needs at least 2 days of prices (have %d). Run update daily, "
                         "or add sold prices with `add`." % len(pts))
    left, right, top, bottom = 72, 24, 48, 48
    w, h = width - left - right, height - top - bottom
    d0 = parse_date(pts[0][0])
    xs = [(parse_date(d) - d0).days for d, _ in pts]
    span = max(1, xs[-1])
    vals = [v for _, v in pts]
    ticks = nice_ticks(min(vals), max(vals))
    y_lo, y_hi = ticks[0], ticks[-1]

    def X(x):
        return left + w * x / float(span)

    def Y(v):
        return top + h - h * (v - y_lo) / float(y_hi - y_lo)

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
           'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">' % (
               width, height, width, height),
           '<rect width="100%" height="100%" fill="#ffffff"/>']
    if title:
        out.append('<text x="%d" y="28" font-size="16" font-weight="600" fill="#111827">%s</text>'
                   % (left, _esc(title)))
    for t in ticks:
        y = Y(t)
        out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#e5e7eb" stroke-width="1"/>'
                   % (left, y, left + w, y))
        out.append('<text x="%d" y="%.1f" font-size="12" fill="#6b7280" text-anchor="end">%s</text>'
                   % (left - 8, y + 4, _esc(_label(t, cur))))
    out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#9ca3af" stroke-width="1"/>' % (
        left, top + h, left + w, top + h))
    idx = sorted(set([0, len(pts) // 2, len(pts) - 1]))
    for i in idx:
        anchor = "start" if i == 0 else ("end" if i == len(pts) - 1 else "middle")
        out.append('<text x="%.1f" y="%d" font-size="12" fill="#6b7280" text-anchor="%s">%s</text>'
                   % (X(xs[i]), top + h + 20, anchor, pts[i][0]))
    path = " ".join("%s%.1f,%.1f" % ("M" if i == 0 else "L", X(x), Y(v))
                    for i, (x, v) in enumerate(zip(xs, vals)))
    out.append('<path d="%s" fill="none" stroke="#2563eb" stroke-width="2.5" '
               'stroke-linejoin="round" stroke-linecap="round"/>' % path)
    if len(pts) <= 60:
        for x, v in zip(xs, vals):
            out.append('<circle cx="%.1f" cy="%.1f" r="3" fill="#2563eb"/>' % (X(x), Y(v)))
    last_x, last_v = X(xs[-1]), vals[-1]
    out.append('<text x="%.1f" y="%.1f" font-size="12" font-weight="600" fill="#111827" '
               'text-anchor="end">%s</text>' % (last_x, Y(last_v) - 10, _esc(money(last_v, "jpy" if cur == "\u00a5" else "usd"))))
    out.append("</svg>")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- commands

def do_update(data_dir, ids, today, refresh=False):
    """Fetch and append today's rows. Returns {"added", "skipped", "failed"}."""
    path = os.path.join(data_dir, "prices.csv")
    rows = read_rows(path)
    done = set((r["item_id"]) for r in rows
               if r.get("date") == today.isoformat() and r.get("source") in API_SOURCES)
    cache_dir = os.path.join(data_dir, "cache")
    added, skipped, failed = [], [], []
    try:
        for iid, prefer in ids:
            if iid.startswith("sealed/"):
                skipped.append((iid, "sealed: add its price with `add`"))
                continue
            if iid in done:
                skipped.append((iid, "already has today's row"))
                continue
            try:
                card = fetch_json(card_url(iid), cache_dir, UPDATE_TTL, refresh)
            except NotFound as exc:
                failed.append((iid, str(exc)))
                continue
            row = row_for_card(card, today, prefer)
            if row is None:
                failed.append((iid, "OPTCG API has no price for it"))
                continue
            added.append(row)
            done.add(iid)
    finally:
        append_rows(path, added)    # keep what we got even if the API stops us halfway
    return {"added": added, "skipped": skipped, "failed": failed}


def make_manual_row(item_id, price, name, kind, source, date, jpy=None, variant=""):
    if kind not in ("card", "sealed"):
        raise PriceError("--kind is card or sealed")
    if kind == "sealed" and not item_id.startswith("sealed/"):
        raise PriceError("sealed item ids look like sealed/<slug>, e.g. sealed/delta-reign-etb")
    if jpy is None and (price is None or price <= 0):
        raise PriceError("the price must be above 0 (or give --jpy)")
    if jpy is not None and jpy <= 0:
        raise PriceError("--jpy must be above 0")
    if not source or "," in source:
        raise PriceError("--source is one word like ebay-sold, tcgplayer-sold or user")
    return {"date": date.isoformat(), "item_id": item_id, "name": name or "", "kind": kind,
            "variant": variant or "", "source": source,
            "price_usd": "" if price is None else "%.2f" % price,
            "price_jpy": "" if jpy is None else "%.0f" % jpy}


def render_show(item_id, rows, pts, trend):
    cur = series_currency(rows, item_id)
    lines = []
    name = next((r["name"] for r in reversed(rows) if r.get("name")), "")
    lines.append("%s%s" % (item_id, "  " + name if name else ""))
    if rows:
        lines.append("")
        lines.append("  %-10s %-17s %-16s %10s %10s" % ("date", "source", "variant", "USD", "JPY"))
        for r in rows[-30:]:
            lines.append("  %-10s %-17s %-16s %10s %10s" % (
                r["date"], r.get("source", "")[:17], r.get("variant", "")[:16],
                r.get("price_usd", ""), r.get("price_jpy", "")))
        if len(rows) > 30:
            lines.append("  (%d older rows not shown)" % (len(rows) - 30))
    else:
        lines.append("  no rows in prices.csv yet")
    if pts:
        st = stats(pts)
        lines.append("")
        lines.append("  %s  %s to %s, %d day(s)" % (sparkline([v for _, v in pts]), st["from"],
                                                    st["to"], st["points"]))
        msg = "  first %s, last %s, high %s (%s), low %s" % (
            money(st["first"], cur), money(st["last"], cur), money(st["high"], cur), st["high_on"],
            money(st["low"], cur))
        if st["change_pct"] is not None and st["points"] > 1:
            msg += ", change %+.1f%%" % st["change_pct"]
        lines.append(msg)
        if st["off_high_pct"]:
            lines.append("  %.1f%% under its high" % -st["off_high_pct"])
    if trend:
        days = trend.get("usd_days") or {}
        lines.append("")
        lines.append("  Quick trend (OPTCG API 13-day market price, USD, %s):" % (trend["variant"] or "card"))
        if days:
            ks = sorted(days)
            lines.append("    oldest %s (Day%d)   newest %s (Day%d)" % (
                money(days[ks[-1]], "usd"), ks[-1], money(days[ks[0]], "usd"), ks[0]))
        if trend.get("change_13_vs_7") is not None:
            lines.append("    13-day vs 7-day ago: %+.1f%% (%s)" % (
                trend["change_13_vs_7"], "rising" if trend["change_13_vs_7"] > 0 else "falling"))
    lines.append("")
    lines.append("Past prices do not predict the next one. Not financial advice.")
    return "\n".join(lines) + "\n"


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dir", default="cards", help="data folder (default cards)")
    common.add_argument("--today", help="pretend today is YYYY-MM-DD")
    common.add_argument("--json", action="store_true", help="machine output")
    ap = argparse.ArgumentParser(description="Price Tracker: every card's price, charted.")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("update", parents=[common], help="today's OPTCG prices -> prices.csv")
    p.add_argument("ids", nargs="*", help="One Piece card ids (default: collection + watchlist)")
    p.add_argument("--refresh", action="store_true", help="ignore the cache")

    p = sub.add_parser("add", parents=[common], help="add a price you read yourself")
    p.add_argument("item_id")
    p.add_argument("price", type=float, nargs="?", default=None, help="USD (omit when using --jpy)")
    p.add_argument("--name", default="")
    p.add_argument("--kind", choices=["card", "sealed"])
    p.add_argument("--source", default="user", help="ebay-sold, tcgplayer-sold, user, ...")
    p.add_argument("--date", help="the day of the sale (default today)")
    p.add_argument("--jpy", type=float, help="yen price (JP market); stored in price_jpy instead of price_usd")
    p.add_argument("--variant", default="")

    p = sub.add_parser("show", parents=[common], help="history + sparkline + quick trend")
    p.add_argument("item_id")
    p.add_argument("--days", type=int)
    p.add_argument("--source")
    p.add_argument("--no-fetch", action="store_true", help="do not ask the API for the quick trend")

    p = sub.add_parser("chart", parents=[common], help="an SVG line chart")
    p.add_argument("item_id")
    p.add_argument("--svg", required=True, help="output file")
    p.add_argument("--days", type=int)
    p.add_argument("--source")
    p.add_argument("--title")

    p = sub.add_parser("movers", parents=[common], help="biggest percent changes")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--min-price", type=float, default=0.0, help="ignore items under this USD")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    try:
        return run(args)
    except PriceError as exc:
        sys.stderr.write("prices: %s\n" % exc)
        return 1


def run(args):
    today = parse_date(args.today, "--today") if args.today else datetime.date.today()
    path = os.path.join(args.dir, "prices.csv")

    if args.cmd == "update":
        ids = [(i, None) for i in args.ids] if args.ids else tracked_ids(args.dir)
        if not ids:
            raise PriceError("nothing to update: give card ids, or list them in %s/watchlist.txt "
                             "or %s/collection.csv" % (args.dir, args.dir))
        res = do_update(args.dir, ids, today, args.refresh)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        for r in res["added"]:
            amt = money(float(r["price_jpy"]), "jpy") if r.get("price_jpy") else (
                money(float(r["price_usd"]), "usd") if r["price_usd"] else "")
            print("  %-13s %-26s %-16s %10s" % (r["item_id"], r["name"][:26], r["variant"], amt))
        for iid, why in res["skipped"]:
            print("  %-13s skipped: %s" % (iid, why))
        for iid, why in res["failed"]:
            print("  %-13s FAILED: %s" % (iid, why))
        print("%d row(s) added to %s for %s." % (len(res["added"]), path, today.isoformat()))
        return 0

    rows = read_rows(path)

    if args.cmd == "add":
        kind = args.kind or ("sealed" if args.item_id.startswith("sealed/") else "card")
        date = parse_date(args.date, "--date") if args.date else today
        name = args.name or next((r["name"] for r in rows if r["item_id"] == args.item_id), "")
        row = make_manual_row(args.item_id, args.price, name, kind, args.source, date,
                              jpy=args.jpy, variant=args.variant)
        append_rows(path, [row])
        if args.json:
            print(json.dumps(row, indent=2, ensure_ascii=False))
        else:
            amt = ("\u00a5" + row["price_jpy"]) if row["price_jpy"] else ("$" + row["price_usd"])
            print("added %s %s %s (%s) to %s" % (row["date"], row["item_id"], amt,
                                                 row["source"], path))
        return 0

    if args.cmd == "show":
        mine = sorted((r for r in rows if r["item_id"] == args.item_id
                       and (not args.source or r.get("source") == args.source)),
                      key=lambda r: r["date"])
        pts = series(rows, args.item_id, args.source, args.days, today)
        trend = None
        if len(pts) < 7 and not args.no_fetch and not args.item_id.startswith("sealed/"):
            try:
                rows = fetch_json(trend_url(args.item_id), os.path.join(args.dir, "cache"), PRICE_TTL)
                trend = quick_trend(rows)
            except PriceError as exc:
                sys.stderr.write("quick trend unavailable: %s\n" % exc)
        if args.json:
            print(json.dumps({"item_id": args.item_id, "rows": mine, "series": pts,
                              "stats": stats(pts), "sparkline": sparkline([v for _, v in pts]),
                              "quick_trend": trend}, indent=2, ensure_ascii=False))
        else:
            sys.stdout.write(render_show(args.item_id, mine, pts, trend))
        return 0

    if args.cmd == "chart":
        pts = series(rows, args.item_id, args.source, args.days, today)
        name = next((r["name"] for r in rows if r["item_id"] == args.item_id and r["name"]), "")
        cur = series_currency(rows, args.item_id)
        title = args.title or "%s%s, %s" % (name + " " if name else "", "(" + args.item_id + ")", cur.upper())
        svg = svg_chart(pts, title, cur="\u00a5" if cur == "jpy" else "$")
        folder = os.path.dirname(args.svg)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.svg, "w", encoding="utf-8") as fh:
            fh.write(svg)
        if args.json:
            print(json.dumps({"svg": args.svg, "points": len(pts)}))
        else:
            print("wrote %s (%d points, %s to %s)" % (args.svg, len(pts), pts[0][0], pts[-1][0]))
        return 0

    # movers
    found, short = movers(rows, args.days, today, args.top, args.min_price)
    if args.json:
        print(json.dumps({"days": args.days, "today": today.isoformat(), "movers": found,
                          "not_enough_history": short}, indent=2, ensure_ascii=False))
        return 0
    print("Biggest moves over %d days, to %s (USD)" % (args.days, today.isoformat()))
    print("")
    for m in found:
        print("  %+7.1f%%  %-26s %-30s %s (%s) -> %s (%s)" % (
            m["change_pct"], m["item_id"][:26], m["name"][:30], money(m["from"]), m["from_date"],
            money(m["to"]), m["to_date"]))
    if not found:
        print("  nothing to compare yet")
    if short:
        print("")
        print("  %d item(s) have no price from %d days ago yet: %s" % (
            len(short), args.days, ", ".join(short[:8]) + (" ..." if len(short) > 8 else "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
