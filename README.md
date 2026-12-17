# The Card skill — One Piece TCG, Japan edition

11 Claude skills that find the rarest One Piece Card Game drops, track where they're in stock, line up your order the second they release, and resell at the peak. Nothing is bought or sold without your yes.

Free, MIT, no signup, no API key. The tools are plain Python that read public
data: card data and USD reference prices from the OPTCG API, release dates and
news from Bandai's official Japanese site (www.onepiece-cardgame.com), store
pages, and your own files. Yen prices are yours to add: there is no free JP-yen
price API for One Piece, so `price_jpy` rows come from Mercari sold listings,
suruga-ya and card shops that you read.

One finds the rarest upcoming One Piece card drops in Japan. Another finds where they're
available (Bandai Card Games Store, Amazon.co.jp, Joshin, Bic Camera, suruga-ya,
card shops). One gets them on release for you: it is on the page before the drop,
fills the cart, and stops at the last button for your yes. And the craziest one
is the resale skill. Every week it scans the upcoming drops, lines up the ones
worth buying, watches what you hold, and tells you when to sell on Mercari: on
the way down from the peak, with the listing already drafted.

And nothing is bought, listed or sold until you say yes. No bots: no CAPTCHA
tricks, no queue tricks, one account, the store's limits.

## Install

Paste this into Claude:

```
https://github.com/MaxenceCrvlh/card-skill-op-jp

install skill
```

Or as a plugin, in Claude Code:

```
/plugin marketplace add MaxenceCrvlh/card-skill-op-jp
/plugin install card-skill-op-jp@card-skill-op-jp
```

Claude Code namespaces plugin skills, so installed as a plugin they show up as
`/card-skill-op-jp:card-scout` and so on. Copy the folders instead if you want plain
`/card-scout`:

```bash
git clone https://github.com/MaxenceCrvlh/card-skill-op-jp.git
cp -r card-skill-op-jp/card-* ~/.claude/skills/
```

Project-local instead of global: copy the same folders into your repo's
`.claude/skills/`. No Claude Code at all? Paste any single `SKILL.md` at the
top of a chat and it runs as a mode. You lose the Python tools, but the method
works.

The tools need Python 3.8 or newer. Nothing to pip install. Your rules live in
`cards/config.json`: copy `card-budget/config.example.json` there and make every
number yours. Buying and selling in a store happens in your own browser, signed
in by you, through Claude in Chrome.

## The eleven

| command | job | what it does |
| --- | --- | --- |
| `/card-scout` | Drop Scout | Researches the upcoming drops (Bandai's official Japanese site first, every drop with a source), scores each 0-100 on what makes sealed product scarce, and flags the ones worth it. Spots new sets on the OPTCG API. |
| `/card-stock` | Stock Finder | Checks every store page you watch, one polite request each, and reads the store's own availability and price. Pages it can't read, Claude checks in your browser. |
| `/card-snipe` | Release Sniper | Plans the order, has you on the page before the drop, fills the cart, and stops at "Place order" until you type yes for that exact order and total. |
| `/card-resale` | Resale | The Monday run: proposes this week's buys inside your budget, checks everything you hold against its price history, says hold or sell, drafts the listing, works out the Mercari fees. |
| `/card-price` | Price Tracker | Logs OPTCG reference prices in USD for every card you watch, once a day, plus the yen prices you add from Mercari sold / suruga-ya / card shops. Sparklines, SVG charts, biggest movers — in yen when you have yen rows. |
| `/card-grade` | Grader | Measures centering from a photo against PSA's and CGC's published limits, walks corners, edges and surface, and works out whether grading is worth the fee. |
| `/card-rarity` | Rarity Checker | Ranks a set's chase cards by market price, flags the manga and parallel printings, and works out the expected value of a pack. |
| `/card-collect` | Collection Keeper | Your binder: what you own, what you paid, what it's worth today, gain or loss, set completion. |
| `/card-fake` | Fake Spotter | Scores a listing's risk with every red flag and why, checks whether a card number can exist in its set, and walks the card-in-hand checks. |
| `/card-ship` | Shipper | Picks the right way to ship each sale in Japan (定形外郵便+特定記録, レターパック, ゆうパック, 簡易書留 over ¥30,000), prints the packing checklist, and tracks what's due. |
| `/card-budget` | Budget Keeper | Your monthly limit, per-item cap and per-product quantity. Every buy is checked before it is lined up. |

## How to use it

Everything lands in a `cards/` folder in your project, and each skill reads
what the last one wrote:

```
scout -> stock -> budget -> snipe                    (get it on release)
resale weekly = scout + budget -> proposals -> snipe (the Monday run)
price -> resale peak -> resale list -> ship          (sell at the peak)
rarity / grade / fake / collect                      (know what you hold)
```

An example, with real data from 17 December 2026:

1. **`/card-scout`** "what's dropping?" It reads Bandai's Japanese news and
   product pages and writes `cards/drops.json`: the OP-19 booster box, out
   27 February 2027 in Japan (confirmed on www.onepiece-cardgame.com), EB-06 on
   30 January 2027, and PEB-01 on 24 April 2027. JP dates run ahead of the
   English site, so trust the Japanese pages. Nothing clears your bar of 75,
   so nothing is worth buying this week. Most weeks the answer is no. That is
   the point.
2. **`/card-rarity`** "what are the chase cards in OP-01 Romance Dawn?"
   Shanks (Parallel) (Manga) (OP01-120) at $1,532.80 reference, Zoro (Parallel)
   (OP01-001) $644.09, Doflamingo (Parallel) (OP01-060) $200.90, Yamato
   (Parallel) (OP01-121) $100.13 — the parallel and manga printings are where
   the money is (manga Shanks $1,532.80 vs regular $4.18). A pack is worth
   about half its price on average on community pull-rate estimates.
3. **`/card-stock`** checks the pages you watch, one request each: Amazon.co.jp
   in stock, Joshin web shop out of stock, suruga-ya in stock at its own price.
   A page that answers "too many requests" is marked unknown and Claude looks at
   it in your browser instead.
4. **`/card-budget`** and **`/card-snipe`** for the next starter deck: two decks
   PASS inside your monthly yen budget, three are blocked: "quantity: 3 is
   over your max of 2 per product". The order is READY and your yes line is
   "yes, buy 2". "sure, go for it" is not a yes for that order and is refused.
5. **`/card-price`** logs the OPTCG reference prices every day in USD, and you add
   the yen prices you read on Mercari sold listings:
   `prices.py add OP01-121 --jpy 15000 --source mercari-sold`. The Yamato
   parallel (OP01-121) — watch it with `prices.py chart OP01-121`; with yen rows
   present the chart is in yen (¥).
6. **`/card-resale`** on a held Shanks (Parallel) (Manga) OP01-120: it peaked
   and is now down past your 8 % trail and over your 30 % minimum gain. SELL.
   On Mercari the fee is 10 % of the item price (`resale.py fees --price ... --market mercari`),
   you get the rest, minus shipping. It drafts the listing; you say yes before
   anything is posted.
7. **`/card-ship`** for that sale: a high-value card goes レターパックライト/プラス
   or ゆうパック, and from ¥30,000 add 簡易書留 so Mercari's protection holds.

Set the Monday run once, as a scheduled task in your Claude app (or `/schedule`
in Claude Code). A scheduled run has nobody to say yes, so it only proposes
and reports. You approve the buys and the listings when you read it.

## The tools

All standard-library Python. The network tools are polite about it: one
honest user agent, a cache in `cards/cache/optcg/`, and they stop on
"too many requests" (429) or "forbidden" (403) instead of working around it.

```bash
python3 card-scout/scout.py sets                                   # newest sets on the OPTCG API, NEW ones flagged
python3 card-scout/scout.py score                                  # score every drop in cards/drops.json
python3 card-stock/stock.py check                                  # every page in cards/watch.json
python3 card-snipe/snipe.py ready                                  # release time, T-minus, checklist, yes line
python3 card-resale/resale.py weekly                               # the Monday run
python3 card-resale/resale.py peak OP01-120                        # hold or sell
python3 card-resale/resale.py fees --price 1532.80 --market mercari # what you keep on Mercari
python3 card-price/prices.py update                                # today's OPTCG reference prices (USD) for everything you watch
python3 card-price/prices.py add OP01-121 --jpy 15000 --source mercari-sold --name "Yamato (Parallel)"
python3 card-price/prices.py chart OP01-121 --svg yamato.svg        # a price chart (¥ when you have yen rows)
python3 card-grade/grade.py centering --front 41 34 38 36          # 55/45? which grade it allows
python3 card-rarity/chase.py set OP-01 --top 10                    # the chase cards
python3 card-rarity/chase.py ev OP-01 --rates card-rarity/rates.example.json --pack-price 4.99
python3 card-collect/binder.py value                               # what your binder is worth
python3 card-fake/fakecheck.py number "OP01-121" --set OP-01       # can this card exist?
python3 card-ship/ship.py pack --value 15000 --marketplace mercari # how to ship it in Japan
python3 card-budget/budget.py status                               # spent, left, profit
```

```bash
python3 -m unittest discover -s tests -v
```

The tests run offline, on small fixtures cut from real OPTCG API responses and
real Bandai Japan product pages.

## Fine print

**Not financial advice.** This is software that reads public data and does
arithmetic. Sealed product and cards can fall below what you paid, and many
do. The peak is only known afterwards: the resale rule sells on the way down
from the high, by a trailing rule you set. It cannot see the future. Only
spend money you can afford to lose.

**Nothing is bought, listed or sold without your yes.** Claude can fill a cart
or a listing form in your own browser, then it stops at the last button and
asks: the item, the quantity, the store and the total. Your yes is recorded
word for word. You sign in and save your own payment and address at the store.
Claude never types card numbers, passwords or one-time codes.

**No bots.** It never solves or skips a CAPTCHA, never jumps or multiplies a
queue, uses one account and one address, keeps to each store's per-customer
limit, and refreshes no faster than your setting. Big drops sell out in
seconds; sometimes it will miss. Check each store's terms.

**The data comes from free public sources.** Card data and USD reference prices
come from the OPTCG API (optcgapi.com), a free community API with no key —
English catalog, USD market prices, refreshed about once a day. There is no
free JP-yen price API for One Piece (the community feeds dropped their yen
feeds in November 2026), so yen prices in `prices.csv` are added by hand from
Mercari sold listings, suruga-ya and card shops, with the source named. Release
dates and news come from Bandai's official Japanese site
(www.onepiece-cardgame.com); JP dates run ahead of the English ones. They move.
Check anything that matters before you act on it.

**Fees and postage change.** The Mercari, eBay and TCGplayer fee rules in
`card-resale/fees.json` and the Japan Post / らくらくメルカリ便 shipping rules
in `card-ship/rules.json` were checked on 17 December 2026, with their sources.
Japan Post changes prices and limits often. Check them again before you rely on
them.

**Grades and fakes are estimates.** Centering only caps a grade; the grader
judges the whole card. A high fake-risk score is a reason to walk away; a low
one is not a guarantee. Buy where there is buyer protection.

One Piece and the One Piece Card Game are trademarks of Eiichiro Oda / Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated with the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any store named.

## Files

```
card-scout/    SKILL.md, scout.py, drops.example.json
card-stock/    SKILL.md, stock.py
card-snipe/    SKILL.md, snipe.py
card-resale/   SKILL.md, resale.py, fees.json
card-price/    SKILL.md, prices.py
card-grade/    SKILL.md, grade.py, standards.json
card-rarity/   SKILL.md, chase.py, rates.example.json
card-collect/  SKILL.md, binder.py
card-fake/     SKILL.md, fakecheck.py
card-ship/     SKILL.md, ship.py, rules.json
card-budget/   SKILL.md, budget.py, config.example.json
tests/         unittest suite + offline fixtures
```

MIT. Made by [MaxenceCrvlh](https://github.com/MaxenceCrvlh).
