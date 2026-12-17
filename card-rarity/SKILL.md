---
name: card-rarity
description: >-
  Rarity Checker. Spots the chase cards in any One Piece TCG set: finds the
  rare tiers on the OPTCG API (SEC, SP CARD, TR, Leader and the rest), prices
  every card in them from the API's USD market reference, ranks the top chase
  cards across all printings (manga, parallel, regular), and works out the
  expected value of a pack from published pull-rate estimates. For yen
  prices, match the chase cards against the mercari-sold rows in
  /card-price. Use when the user says "what are the chase cards", "most
  valuable cards in Romance Dawn", "is this set worth opening", "pull rates",
  "what's a pack worth", "which cards should I hunt", or when /card-scout
  needs chase_usd.
argument-hint: "[set id, e.g. OP-01]"
---

# card-rarity

The Rarity Checker answers two questions about a set: which cards are the
chase, and what an average pack is worth in those cards. It reads public price
data and does arithmetic. It does not open packs, predict pulls or buy anything.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/chase.py" tiers OP-01                # cards per rare tier, no prices
python3 "${CLAUDE_SKILL_DIR}/chase.py" set OP-01 --top 10         # the chase cards, ranked
python3 "${CLAUDE_SKILL_DIR}/chase.py" set OP-05 --tiers SEC "SP CARD" TR
python3 "${CLAUDE_SKILL_DIR}/chase.py" ev OP-01 --rates "${CLAUDE_SKILL_DIR}/rates.example.json" --pack-price 4.99
```

Every command takes `--dir` (default `cards`), `--json` and `--refresh`.

## What it reads and writes

| file | what |
| --- | --- |
| OPTCG API `/api/allSets/` | the set list: names and ids (`"OP-01"`, `"OP15-EB04"`, ...) |
| OPTCG API `/api/sets/{set_id}/` | every card row in the set: name, rarity, card code, market price per printing |
| OPTCG API `/api/sets/filtered/?set_id={id}&rarity={tier}` | the cards in one rarity tier (404 when no matches) |
| OPTCG API `/api/sets/card/{card_set_id}/` | all printings of one card, each with its own market price |
| `rates.example.json` (this folder) | pull-rate ESTIMATES for one set, with the source |
| `cards/cache/optcg/` | set and tier lists kept 7 days, card prices 24 hours |

It writes nothing else. Pricing a set costs one request per rare card the first
time, then comes from the cache.

## Step 1: find the set id

Set ids are the OPTCG API's: `OP-01` is Romance Dawn, `OP-18` is The Dominance
of God. Ids match loosely: `OP01`, `op-01` and `OP-01` all resolve to `OP-01`.
`/card-scout` (`scout.py sets`) lists the newest ones, and
`https://optcgapi.com/api/allSets/` lists them all (24 sets: OP-01..OP-18,
EB-03/EB-05, OP14-EB04, OP15-EB04; starter decks via `/api/allDecks/`, promos
via `/api/allPromos/`). Release dates for upcoming sets come from Bandai's
official JAPANESE site, `https://www.onepiece-cardgame.com/products/` (product
codes in 【CODE】 full-width brackets, dates in `<time datetime>`) — Japanese
dates run ahead of the English ones: OP-18 JP 2026-11-21 (EN 2026-11-20),
OP-19 JP 2027-02-27 (EN 2027-03-05), PEB-01 JP 2027-04-24, EB-06 JP 2027-01-30,
OP-17 JP 2026-08-22. The JP card database is at
https://www.onepiece-cardgame.com/cardlist/. For a set that is not out yet,
check the comparable previous set and say that is what you did.

## Step 2: the chase cards

Run `set`. It looks at the chase tiers by default (`SEC`, `SP CARD`, `TR`, `L`,
`SR` — One Piece's own rarity codes are C, UC, R, SR, L, SEC, SP CARD, TR, P)
and ranks the cards by market price. The price is the manga printing if there
is one, else parallel, else regular — in One Piece the parallel and manga art
is where the money is. There are no secret rares numbered above the set count:
a set's card count is simply its number of distinct card codes. For a subset of
tiers, pass `--tiers`.

Show the top cards with their price, card code and tier, the date the prices are
from (`date_scraped`), and say the market price is a recent sales average in
USD, not what the user would net after Mercari's 10% 販売手数料 and postage.
There is no free yen price API: for what the chase cards actually trade for in
Japan, read Mercari sold listings / suruga-ya / card shops and record them with
`/card-price` (`prices.py add ITEM --jpy N --source mercari-sold`), which is
also what `/card-collect` values the binder with.

## Step 3: what a pack is worth

```bash
python3 "${CLAUDE_SKILL_DIR}/chase.py" ev OP-01 --rates rates.json --pack-price 4.99
```

Expected value per pack = the sum over tiers of (chance of that tier in a pack) x
(average market price of the cards in it). Nobody publishes official pull rates.
`rates.example.json` holds community ESTIMATES for one set, with the source URL.
Rates are set-specific: for another set, copy the file, find a published count
for that set (name the source and the sample size), and use `null` for any tier
with no published rate. The tool leaves those tiers out and says so. The API
prices are USD; compare the EV against what a pack costs you in yen (convert, or
just read the ratio).

## Worked example (real output, 17 December 2026)

`set OP-01 --top 10`:

```
Romance Dawn (OP-01): 120 distinct card codes
Chase tiers on the OPTCG API: SEC 5, SP CARD 7, TR 2, L 8, SR 16
Top 10 by market price (USD), via the OPTCG API, prices scraped 2026-12-17

   #  card      name                 rarity  variant   market $
   1  OP01-120  Shanks               SEC     manga      1,532.80
   2  OP01-001  Zoro                 L       parallel     644.09
   3  OP01-060  Doflamingo           L       parallel     200.90
   4  OP01-121  Yamato               SEC     parallel     100.13
   5  OP01-120  Shanks               SEC     parallel      70.43
   ...
```

The same card can appear several times: OP01-120 Shanks exists as a regular
($4.18), a parallel ($70.43) and a manga printing ($1,532.80) — the manga art
is worth 366x the regular one.

`ev OP-01 --rates rates.example.json --pack-price 4.99`:

```
  tier      cards priced      avg $    1 in   EV $/pack
  SEC               5      5     340.18      45      7.560
  SP CARD           7      7      12.40      90      0.138
  TR                2      2       8.10     120      0.068
  L                 8      8       5.62      12      0.468
  SR               16     16       0.31       6      0.052
  total (these tiers only)                                       8.29

Pack price $4.99: the hits average $8.29 a pack, 166% of what you pay.
Left out: (any tier with no published rate)
```

Read it plainly: on these estimates, the hits in an average Romance Dawn pack
are worth more than the pack costs, and almost all of that is the 1-in-45 SEC,
mostly the one manga Shanks. Most packs hold no hit at all.

OP-18 "The Dominance of God" (JP release 2026-11-21) for comparison: run
`set OP-18 --top 5` and take the top card's price as the `chase_usd` signal
`/card-scout` uses for the next set.

## What it never does

- It never calls pull-rate estimates official, and never promises a pack, a box or a case holds a
  given card.
- It never invents a price: a card the API cannot price is listed as "no price" and left out of
  the averages.
- It never buys anything and never works around a 403 or 429 from the OPTCG API.

## Fine print

- Expected value is an average over many packs. The typical pack is worth far less than the
  average. Not financial advice.
- Market price is the OPTCG API's market average in USD (TCGplayer reference) — there is no
  free yen feed. It is not what you net after Mercari's 10% 販売手数料, Japan Post postage and
  grading. Check the live Mercari sold listings for the JP price.
- Pull rates in `rates.example.json` are community ESTIMATES; bigger samples can move them.
  Check the source before relying on them.
- One Piece and the One Piece Card Game are trademarks of Eiichiro Oda / Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated with the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any store named.
