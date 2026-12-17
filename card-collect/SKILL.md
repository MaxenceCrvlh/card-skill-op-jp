---
name: card-collect
description: >-
  Collection Keeper. Keeps your One Piece TCG binder and its value: every card
  and sealed product you own in cards/collection.csv, with what you paid in
  yen. Looks cards up on the OPTCG API (name, set, rarity, printing) and the
  official Japanese card list, values the binder from the latest prices
  card-price recorded (yen rows from Mercari sold / suruga-ya / card shops
  win over the USD reference), shows gain and loss per item and in total, your
  top cards, and how much of a set you own. Unpriced items are listed, never
  guessed. Use when the user says "add this card", "what's my binder worth",
  "my collection", "how much am I up", "my top cards", "how much of Romance
  Dawn do I have", or "export my collection".
argument-hint: "[add ITEM --cost N | value | top 10 | set SET_ID]"
---

# card-collect

The Collection Keeper is the record of what you own. card-snipe adds what it
buys as `incoming`; you add the rest. Everything else in the pack reads this
file: card-price tracks the prices of what is in it, card-resale checks it for
sell signals, card-ship looks up names from it.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/binder.py" add OP01-121 --cost 15000 --bought-on 2026-04-18 --store "Mercari"
python3 "${CLAUDE_SKILL_DIR}/binder.py" add sealed/op18-booster-box --qty 2 --cost 11000 --name "OP-18 The Dominance of God Booster Box"
python3 "${CLAUDE_SKILL_DIR}/binder.py" add OP01-120 --cost 140000 --grade "PSA 10"
python3 "${CLAUDE_SKILL_DIR}/binder.py" list [--status held]
python3 "${CLAUDE_SKILL_DIR}/binder.py" value
python3 "${CLAUDE_SKILL_DIR}/binder.py" top 10 [--by gain]
python3 "${CLAUDE_SKILL_DIR}/binder.py" set OP-01 [--missing]
python3 "${CLAUDE_SKILL_DIR}/binder.py" export --csv binder.csv
```

Every command takes `--dir` (default `cards`), `--json` and `--today YYYY-MM-DD`.

## What it reads and writes

| file | what |
| --- | --- |
| `cards/collection.csv` | `item_id,name,kind,set,variant,qty,cost_each,bought_on,store,grade,status,sold_on,sold_price,note`; status `incoming`, `held`, `listed`, `sold` |
| `cards/prices.csv` | read only: the latest price per item — `price_jpy` rows (you add them, see /card-price) win when they exist, else `price_usd` (the OPTCG reference) |
| `cards/cache/` (`collect-*.json`) | OPTCG API card and set responses, kept 7 days |

## The rules

- **Ids.** An OPTCG card id for singles (`OP01-121`), `sealed/<slug>` for
  sealed product (`sealed/op18-booster-box`). Find a card's id with /card-rarity,
  on the OPTCG API, or in Bandai's official JAPANESE card database at
  https://www.onepiece-cardgame.com/cardlist/.
- **Lookup.** `add` reads `https://optcgapi.com/api/sets/card/{id}` (free, no
  key, English catalog) for the name, set, rarity and printing. The printing
  is named the way card-price prices it (`manga`, `parallel`, `regular`); when a
  card has several, it asks for `--variant`. Sealed product has no free
  lookup: give `--name`. Release dates for sets come from Bandai's JAPANESE
  site, https://www.onepiece-cardgame.com/products/ (product codes in 【CODE】
  full-width brackets, dates in `<time datetime>`), which runs ahead of the
  English site.
- **Cost** is what you paid each in yen, tax and shipping included.
- **Value** is the newest price in `cards/prices.csv`: the `price_jpy` row when
  the item has one (added by hand from Mercari sold listings, suruga-ya or card
  shops — there is no free yen price API), else the `price_usd` OPTCG reference.
  Money prints yen-signed (¥) when the item is priced in yen. When one day has
  several sources: `mercari-sold`, then `optcg-market`, then `user`. A graded
  card uses prices whose variant is its grade (`PSA 10`) and is flagged when it
  only has raw prices. Prices over 14 days old are flagged.
- **Gain** = (price - cost each) x qty. Sold rows count as realized gain
  (`sold_price` is per unit), before fees and postage.
- **Set completion** compares what you own (not sold) with the OPTCG API's card
  list for the set (`/sets/{set_id}/`). One Piece sets have no secret rares:
  a set's card count is its distinct card codes.
- **Network**: one door, a card-skill User-Agent, 20 s timeout, cached; it
  stops on HTTP 403 or 429 and never retries around a block. A failed fetch
  falls back to the cache when there is one.

## Steps

1. Adding: run `add` with the id and the cost in yen. Read back what the OPTCG
   API says the card is and check it with the user (name, set, number,
   printing). Ask for the grade if it is slabbed.
2. Prices: run /card-price (`prices.py update`) for the USD reference rows,
   then `prices.py add ITEM --jpy N --source mercari-sold ...` for the yen
   rows you read on Mercari sold listings, suruga-ya or card shops, so every
   card has a price today. Sealed product is priced by hand there only.
3. `value` for the whole binder, `top 10` for the highlights. Say plainly what
   is unpriced and what is stale.
4. For a set the user is chasing: `set SET_ID --missing`.

## Example

A real run on 2026-12-17: four `add` commands looked the cards up on the
OPTCG API, then card-price recorded that day's optcg-market (USD) reference
rows plus hand-read yen rows (mercari-sold). The costs and purchase dates are
made up for the example.

```
$ binder.py add OP01-121 --cost 15000 --bought-on 2026-04-18 --store "Mercari"
Added 1 x Yamato (Parallel) (Romance Dawn, OP01-121, SEC, parallel) at ¥15,000 each, held, bought 2026-04-18.

$ binder.py value
item                    name                            qty  cost each       price  (date, source)                     value                    gain
OP01-121                Yamato (Parallel)                1      ¥15,000  ¥10,013  2026-12-17 mercari-sold     ¥10,013         -¥4,987 (-33.2%)
OP01-120                Shanks (Manga)                   1     ¥140,000  ¥153,280  2026-12-17 optcg-market    ¥153,280        +¥13,280 (+9.5%)
OP01-060                Doflamingo (Parallel)            1      ¥18,000  ¥20,090  2026-12-17 optcg-market      ¥20,090         +¥2,090 (+11.6%)
sealed/op18-booster-box OP-18 Booster Box                2      ¥11,000  ¥11,840  2026-12-17 mercari-sold      ¥23,680        +¥1,680 (+7.6%)

Priced: 4 rows, cost ¥184,000, value ¥207,063, gain +¥23,063 (+12.5%)
Market prices are what copies trade for, not what you would get: Mercari's 10%
販売手数料 and postage come off (resale.py fees --market mercari, ship.py pack
--marketplace mercari). Not financial advice.

$ binder.py set OP-01
Romance Dawn (OP-01), released 2025-03-07 per Bandai's official site: you own 3 of the set's cards (the set count is its distinct card codes, OP01-001 and up).
Owned: 060 Doflamingo, 120 Shanks, 121 Yamato
Missing: the rest of the set, first 20 (--missing for all):
  001 Zoro, 002 Nami, 003 Usopp, ...
```

## What it never does

- Never guesses a price: no price in `cards/prices.csv` means "unpriced".
- Never marks anything sold: sales go through /card-resale (`resale.py sold`),
  which also writes the ledger.
- Never treats a raw card's price as a graded card's value without saying so.

## Fine print

Values are market prices (yen rows you read on Mercari sold / suruga-ya /
card shops, or the USD reference via the OPTCG API), or what you entered:
what copies traded for, not an offer and not what you would net. Prices move
every day. Not financial advice. One Piece card data from the OPTCG API
(optcgapi.com). One Piece and the One Piece Card Game are trademarks of Eiichiro
Oda / Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated
with the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any
store named.
