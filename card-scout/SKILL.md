---
name: card-scout
description: >-
  Drop Scout. Finds the rarest upcoming One Piece TCG drops in Japan and ranks
  them. Lists the newest One Piece TCG sets from the OPTCG API and flags new
  ones, researches upcoming products (official www.onepiece-cardgame.com news
  and product pages first — JP dates run ahead of the English site — then
  retailer pre-order pages in Japan, community news second), records each one
  with its source URL in cards/drops.json, and scores it 0 to 100 with a formula
  anyone can read. Use when the user says "what's dropping", "upcoming One
  Piece sets", "new One Piece cards coming out", "which drops are worth it",
  "scout the next release", "add this pre-order", or on a weekly schedule.
argument-hint: "[sets | add | score]"
---

# card-scout

The Drop Scout keeps one list of upcoming One Piece TCG products for the
Japanese market, each with the page that proves it, and ranks them so the user
spends attention on the few that matter. It finds and ranks. It never buys or
reserves anything: worth-it drops go to `/card-stock`, and only `/card-snipe`
can lead to a purchase, after the user's yes.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/scout.py" sets                      # newest sets, NEW ones flagged
python3 "${CLAUDE_SKILL_DIR}/scout.py" sets --since 2026-06-01   # everything released since a date
python3 "${CLAUDE_SKILL_DIR}/scout.py" add --name "OP-19 Booster Box" --set "OP-19" --product booster-box --release 2027-02-27 \
    --source https://www.onepiece-cardgame.com/products/?subcategory=boosters [--msrp 119.99] [--confirmed] [--signal chase_usd=1532.80 ...]
python3 "${CLAUDE_SKILL_DIR}/scout.py" score                     # score, write back, ranked table
```

Every command takes `--dir` (default `cards`), `--today YYYY-MM-DD` and `--json`.

## What it reads and writes

| file | what |
| --- | --- |
| `cards/drops.json` | the drops and their scores (start from `drops.example.json` in this folder) |
| `cards/state/seen-sets.json` | the sets already seen, so only new ones are flagged |
| `cards/config.json` | `scout.worth_it_score` (default 75) and `scout.horizon_days` (default 90) |
| `cards/cache/optcg/` | OPTCG API and Bandai-site responses, kept 7 days |

## Step 1: what is out

Run `sets`. It reads the OPTCG API's set list (`/api/allSets/`, free, no key)
and takes release dates from Bandai's official **Japanese** products pages
(`https://www.onepiece-cardgame.com/products/?subcategory=boosters|decks|others`,
where every product prints a 【CODE】 in full-width brackets like 【OP-19】 and a
`<time datetime="YYYY-MM-DD">` release date), flags any set not seen before as
NEW. A NEW set means a release just happened: run `/card-rarity` on it. The JP
card database is `https://www.onepiece-cardgame.com/cardlist/`.

**JP dates run ahead of EN.** OP-18 released 2026-11-21 in Japan (the English
site says 2026-11-20), OP-19 is 2027-02-27 in Japan (2027-03-05 in English),
EB-06 is 2027-01-30, PEB-01 is 2027-04-24. Always cite the Japanese page and
use the Japanese date.

## Step 2: what is coming (the weekly research)

Search in this order, and open every page you cite:

1. **Official news, in Japanese.** Bandai's Japan site:
   `https://www.onepiece-cardgame.com/news/` (announcements) and `/products/`
   (every upcoming product with its 【CODE】 and `<time datetime>` Release Date).
   Set names, release dates. A date here is confirmed.
2. **Retailer pre-order pages in Japan.** Bandai Card Games Store, hobby shops,
   Amazon.co.jp, Joshin, Bic Camera, suruga-ya, card shops. They prove a product
   exists and show its pre-order price and limit. (US big boxes like GameStop or
   Walmart stock the English product on the English dates — useful only for the
   EN release.)
3. **Community news** (TCG news sites and the like). Early reveals. These stay
   rumours (`confirmed` false) until a page from 1 or 2 shows the product.

Rules:

- Every drop needs `--source`: the URL of a page you opened that shows it. Put any second source
  in `--note`.
- `--confirmed` only when an official or retailer page shows the product and its date.
- MSRP only from an official page, a store's own price or a trade publication. If nobody states
  it, leave `--msrp` out (it stays null). A reseller's pre-order price is not an MSRP: put it in
  the note.
- Never invent a set, a date, a price or a source. "Not announced" is a fine answer.
- A page that answers 403 or a CAPTCHA is closed to automated reading. Read it in the user's own
  browser with Claude in Chrome if they want, or skip it. Never work around a block.

## Step 3: fill the signals

| signal | what it means | where it comes from |
| --- | --- | --- |
| `special_set` | a special set (an Extra Booster like EB-06): short print window | the official announcement |
| `chase_usd` | the top card's OPTCG reference price, USD | `/card-rarity`: `chase.py set <set id> --top 1` on the set, or on the comparable previous set before release |
| `exclusive` | sold by one store only (a store-exclusive product) | the product page |
| `limit_per_customer` | the store's per-customer limit (0 = none known) | the product page |
| `preorders_sold_out` | pre-orders sold out at the official store or most big retailers | the product pages, news |
| `prior_premium_pct` | how far over MSRP the comparable previous product sells now: (market or sold price minus MSRP) / MSRP x 100 | `/card-price`, plus that product's MSRP (yen rows for JP products) |

Leave a signal out when you do not know it. Unknown signals score nothing, and the
table lists them under "to fill".

## Step 4: score

```bash
python3 "${CLAUDE_SKILL_DIR}/scout.py" score
```

The score is the sum of these points, kept between 0 and 100:

| signal | points |
| --- | --- |
| special set | +20 |
| chase card | $500 or more +20, $200 +15, $100 +10, $50 +5 |
| exclusive to one store | +10 |
| limit per customer | 1 or 2: +10, 3 or 4: +5 |
| pre-orders sold out | +15 |
| comparable product over MSRP | 100% or more +20, 50% +15, 25% +10, 10% +5, under MSRP -10 |
| product | booster box +10, starter deck +8, bundle or collection +5, booster pack or promo +2 |
| rumour (not confirmed) | -5 |

A drop is **worth it** when its score reaches `scout.worth_it_score` (75) and it
releases between today and `scout.horizon_days` (90) from now. Released drops and
drops further out are listed, never worth it. The tool writes `score`, `worth_it`
and `why` (the points that added up) back into `cards/drops.json`.

## Worked example (real output, 17 December 2026)

`sets`, first run in a new folder:

```
       id       name                          released (JP)
  NEW  OP-18    The Dominance of God          2026-11-21
  NEW  EB-05    Extra Booster 05              2026-10-30
  NEW  OP-17    ...                           2026-08-22
  ...
```

(Release dates from www.onepiece-cardgame.com/products; the OPTCG API lists the
sets but carries no dates.)

The research found upcoming products and recent ones (each with its source in
`cards/drops.json`). The chase signal is OP-01 Romance Dawn's top card, the manga
Shanks OP01-120 at $1,532.80 (from `/card-rarity`). `score`:

```
   #  score  worth  release      days  product        name
   1     65  no     2027-02-27     72  booster-box    OP-19 Booster Box
   2     43  no     2027-01-30     44  booster-box    EB-06 Extra Booster Box
   3     58  no     2026-11-21    -26  booster-box    OP-18 The Dominance of God Booster Box
   4     25  no     2027-04-24     98  collection     PEB-01 Premium Card Collection

  1. OP-19 Booster Box
       +20 chase card $1,532.80
       +10 limit 2 per customer
       +15 comparable product sells 55% over MSRP
       +10 product: booster-box
       +10 exclusive to one store
       ...
```

Nothing is worth it yet on this list: OP-19 scores 65 against the 75-point bar
(two signals still to fill: pre-orders sold out and MSRP). The OP-18 box,
already released in Japan on 2026-11-21, is listed for comparison and never
worth it. Say so plainly. When Bandai's Japanese page shows OP-19's MSRP and
pre-order stock, add them and score again.

## On a schedule

Weekly (Claude Code's scheduled tasks, or `/loop`): `sets`, then the research in
step 2 for anything new, `add` or `add --replace` for what changed, `score`, and a
short summary: new sets, new drops, anything worth it with its source link. Hand
worth-it drops to `/card-stock` to watch the stores.

## What it never does

- It never invents a set, a date, a price, a limit or a source, and never marks a rumour confirmed.
- It never buys, reserves or joins a queue. That path is `/card-stock` then `/card-snipe`, and
  nothing is bought without the user's yes for that exact order.
- It never works around a 403, a 429 or a CAPTCHA.

## Fine print

- The score ranks attention. It is not a forecast. Sealed product can sell under MSRP, and a past
  premium does not repeat on cue. Not financial advice.
- The OPTCG API (https://optcgapi.com) is a free community API, no key needed; release dates come
  from Bandai's official Japanese site (www.onepiece-cardgame.com). JP dates run ahead of the
  English site's, and both move.
- Dates, prices and limits change. Open the source again before you act on a drop.
- One Piece and the One Piece Card Game are trademarks of Eiichiro Oda / Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated with the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any store named.
