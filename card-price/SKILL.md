---
name: card-price
description: >-
  Price Tracker. Charts every card's price over time. Once a day it records
  the OPTCG reference price in USD for every card in your collection and
  watchlist into cards/prices.csv; it takes the yen prices you read yourself
  on Mercari sold listings, suruga-ya or card shops and stores them as
  price_jpy with `add --jpy`; it shows the history with a sparkline, draws a
  clean SVG chart and lists the biggest movers — in yen (¥) when the item has
  yen rows, else in USD. Use when the user says "track my cards", "what's my
  Yamato worth now", "price history", "chart this card", "what moved this
  week", "add this sold price", "how much is an OP-19 booster box going for on
  Mercari", or on a daily schedule.
argument-hint: "[update | add | show | chart | movers] [item id]"
---

# card-price

The Price Tracker keeps one price history for everything the user owns or
watches, in `cards/prices.csv`, so other skills can read it: `/card-resale`
uses it for its trailing sell rule, `/card-collect` for what the binder is
worth, `/card-scout` for the premium a product sells at over MSRP.

Japan runs on two columns. There is **no free JP-yen price API for One Piece**
(the community feeds dropped their yen prices in November 2026), so:

- `price_usd` — the OPTCG API reference price (TCGplayer market, USD), written
  automatically by `update`. English catalog, refreshed about once a day.
- `price_jpy` — the real Japanese market price in yen, added **by hand** with
  `add --jpy` from Mercari sold listings (メルカリ sold), suruga-ya (駿河屋),
  or card shops you actually read, with the source named
  (`mercari-sold`, `suruga-ya`, `card-shop`, ...).

`show` and `chart` use **yen when the item has yen rows, USD otherwise**; money
is yen-signed (¥) in that case. `update` never touches `price_jpy`.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/prices.py" update                     # every card in collection + watchlist, USD reference
python3 "${CLAUDE_SKILL_DIR}/prices.py" update OP01-060 OP01-121   # just these
python3 "${CLAUDE_SKILL_DIR}/prices.py" add OP01-121 --jpy 15000 --name "Yamato (Parallel)" \
    --source mercari-sold [--date 2026-12-17] [--variant parallel]
python3 "${CLAUDE_SKILL_DIR}/prices.py" add sealed/op19-booster-box --jpy 18000 --name "OP-19 Booster Box" \
    --kind sealed --source mercari-sold
python3 "${CLAUDE_SKILL_DIR}/prices.py" show OP01-120
python3 "${CLAUDE_SKILL_DIR}/prices.py" chart OP01-120 --svg shanks.svg
python3 "${CLAUDE_SKILL_DIR}/prices.py" movers --days 7
```

Every command takes `--dir` (default `cards`), `--today YYYY-MM-DD` and `--json`.

## What it reads and writes

| file | what |
| --- | --- |
| `cards/prices.csv` | `date,item_id,name,kind,variant,source,price_usd,price_jpy`, one row per item per day per source |
| `cards/collection.csv` | the cards to track (`/card-collect` keeps it; sold ones are skipped) |
| `cards/watchlist.txt` | more card ids, one per line, an optional variant after it, `#` for notes |
| `cards/cache/optcg/` | OPTCG API card responses (reused for 6 hours by `update`, 24 by `show`) |

Item ids: an OPTCG card id for a single (`OP01-120`, `OP01-121`), `sealed/<slug>`
for sealed product (`sealed/op19-booster-box`). Sources: `optcg-market` comes
from the OPTCG API and is always USD; anything you add yourself says where the
price was read (`mercari-sold`, `suruga-ya`, `card-shop`, `user`). A USD price is
the positional argument; a yen price is `--jpy` (omit the USD argument then).

## Setup

Nothing to install. To watch cards you do not own, create `cards/watchlist.txt`:

```
# cards I want
OP01-121
OP01-120          # Shanks (Parallel) (Manga) (Alternate Art)
OP01-060 parallel
```

Card ids come from `/card-rarity`, Bandai's JP card database
(`https://www.onepiece-cardgame.com/cardlist/`), or the OPTCG API
(`https://optcgapi.com/api/sets/filtered/?set_id=OP-01&rarity=SEC` — a 404 means
no matches). The catalog is English, so names are the English card names; ids
like `OP01-121` are the same in Japan.

## Steps

1. **Daily: `update`.** For each card it takes the market price of the manga
   printing if there is one, else parallel, else regular (a variant named in the
   collection or the watchlist wins), from
   `https://optcgapi.com/api/sets/card/{id}/`, which returns one row per
   printing (regular / parallel / manga). The row lands in `price_usd` with
   source `optcg-market`; `price_jpy` stays empty. A card that already has
   today's row is skipped, so running it twice adds nothing. If the API
   answers 429 or 403 it stops, keeps the rows it already has, and says so.
2. **Yen prices: `add --jpy`.** No free API prices yen, so read the JP market
   yourself in the user's browser (Claude in Chrome): Mercari sold listings
   (sold items, not listed), suruga-ya, or a card shop's price. Use three or
   more recent sales where you can, leave out lots and damaged cards, and add
   the median with `--jpy` and `--source mercari-sold` (or `suruga-ya`) and
   `--date` of the sales. Several rows on one day are averaged into one point.
   Sealed product works the same way with `sealed/<slug>` ids.
3. **`show ITEM`.** The rows, a sparkline, first, last, high, low and how far it
   sits under its high — in ¥ when the item has yen rows, in $ otherwise. With
   under 7 days of history it also prints the API's own 13-day USD history
   (`Day1..Day13_Market_Price` from `/api/sets/card/twoweeks/{id}/`) as a quick
   trend.
4. **`chart ITEM --svg file.svg`.** A plain line chart with money and date
   labels (¥ or $). Needs two days or more.
5. **`movers --days 7`.** The biggest percent changes: the latest price against
   the last price on or before seven days ago. Items without a price that old
   are listed separately.

## Worked example (real output, 17 December 2026)

`update`, with the watchlist above:

```
  OP01-121    Yamato                        parallel          $100.13
  OP01-120    Shanks                        manga            $1,532.80
  OP01-060    Doflamingo                    parallel          $200.90
3 row(s) added to cards/prices.csv for 2026-12-17. (USD reference, source optcg-market)
```

`show OP01-120` on day one:

```
  Quick trend (OPTCG API 13-day history, USD, manga):
    Day1 market $1,410.00 ... Day13 market $1,532.80   rising over 13 days
    All printings today: manga $1,532.80, parallel $70.43, regular $4.18
```

The yen side, read on Mercari: the OP-18 "The Dominance of God" booster box
(JP release 2026-11-21) sold for a median ¥12,800 on Mercari on 2026-12-16.
Added with `add sealed/op18-booster-box --jpy 12800 --kind sealed --source
mercari-sold --date 2026-12-16`, then `movers --days 30`:

```
    -8.1%  sealed/op18-booster-box  OP-18 Booster Box ¥13,950 (2026-11-21) -> ¥12,800 (2026-12-16)
```

and `chart sealed/op18-booster-box --svg op18-box.svg` draws that line in yen,
because the item has yen rows. Say what it shows: the box is drifting down from
its opening-week price in Japan but still holds real value.

## What it never does

- It never makes up a price. No price on the OPTCG API means no USD row, and yen prices come only from
  listings the user or Claude actually read, with the source named.
- It never edits or deletes past rows. A wrong row is fixed by hand in the CSV, with the user.
- It never sells, lists or buys. Selling is `/card-resale`, and only after the user's yes.
- It never works around a 403 or 429.

## Fine print

- Prices are recent sales averages or market prices. The USD column is the OPTCG API's TCGplayer
  market reference; the yen column is what you read on JP marketplaces. Neither is what you net after
  marketplace fees, postage and grading, and neither predicts the next price. Not financial advice.
- The OPTCG API (https://optcgapi.com) is a free community API, no key needed, English cards, USD
  prices refreshed about once a day. There is no free yen feed for One Piece; yen rows are manual.
- One Piece and the One Piece Card Game are trademarks of Eiichiro Oda / Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated with the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any store named.
