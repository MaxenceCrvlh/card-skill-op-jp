---
name: card-budget
description: >-
  Budget Keeper. Never spends past your limit. Checks every planned One Piece
  TCG purchase against your own rules before anything is bought: a monthly
  limit in yen (buys minus refunds, consumption tax included), a per-item
  max, a max quantity per product, a reserve you keep back, pre-orders on or
  off, and a blocked list. Keeps the ledger of buys, sales, Mercari fees,
  postage and refunds, and shows spent, remaining and profit to date. Use
  when the user says "set my budget", "my limit is ¥30,000 a month", "can I
  afford this", "how much have I spent", "log this buy", "am I up", or before
  /card-snipe or /card-resale buys anything.
argument-hint: "[check | log | status]"
---

# card-budget

The Budget Keeper is the gate every purchase in this pack passes. card-snipe
and card-resale call the same check (`check_purchase` in `budget.py`) when an
order is planned, and again at checkout with the real total. A BLOCK is final
for that order: it is not shown to the user for a yes and nothing is bought.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/budget.py" check --name "ST-38 Starter Deck" --qty 2 --price 1199
python3 "${CLAUDE_SKILL_DIR}/budget.py" check --name "..." --item-id sealed/op19-booster-box --qty 1 --price 11980 --preorder
python3 "${CLAUDE_SKILL_DIR}/budget.py" log buy --name "..." --item-id sealed/op19-booster-box --qty 2 --price 11980 --amount 26356 --store "Amazon.co.jp"
python3 "${CLAUDE_SKILL_DIR}/budget.py" log sell --name "..." --item-id OP01-120 --qty 1 --price 153280 --store "Mercari"
python3 "${CLAUDE_SKILL_DIR}/budget.py" log fee --name "Mercari 販売手数料" --amount 15328
python3 "${CLAUDE_SKILL_DIR}/budget.py" status
```

Every command takes `--dir` (the data folder, default `cards`), `--json` and
`--today YYYY-MM-DD`. `check` exits 0 on PASS and 1 on BLOCK.

## What it reads and writes

| file | what |
| --- | --- |
| `cards/config.json` | the rules, in the `budget` section (start from `config.example.json` in this folder) |
| `cards/ledger.csv` | every buy, sell, fee, ship and refund: `date,type,item_id,name,qty,unit_price,amount,store,note` |

Amounts are always positive, in yen in the Japanese market. A buy's amount is
the total paid, tax included. A sell's amount is the gross sale price; fees
(Mercari's 10% 販売手数料 on the item price) and postage are their own rows.

## Step 1: set the rules once

If `cards/config.json` does not exist, copy `config.example.json` from this
folder to `cards/config.json`. Then ask the user for each budget value in
plain words, in yen. Only money they can afford to lose.

- **monthly_limit**: the most they spend in one calendar month (default 300; in the JP market set it in yen, e.g. 30000).
- **per_item_max**: the most they pay for one unit, before tax (default 200; set in yen).
- **max_qty_per_product**: the most units of one product in a month (default 2).
- **reserve**: yen of the monthly limit they always keep back (default 0).
- **sales_tax_pct**: their tax rate (default 8). In Japan set it to 10 for the
  消費税. It is only an estimate for planning; the real checkout total replaces
  it at the yes.
- **allow_preorders**: false if they never want to pay before release.
- **blocked**: products they never buy, by item id (`sealed/...`) or by name
  ("booster box" blocks every name that contains "booster box").

A key the user leaves out uses the default, and the tool prints
"Defaults used for: ..." so they can see it. Never change a limit yourself.

## Step 2: check before anything is bought

```bash
python3 "${CLAUDE_SKILL_DIR}/budget.py" check --name "..." --item-id sealed/... --qty 2 --price 1199 --store "..."
```

| rule | blocks when |
| --- | --- |
| monthly limit | what this month already spent (buys minus refunds) plus this total is over `monthly_limit` |
| reserve | the buy would leave less than `reserve` of the month's limit |
| per item | the price of one unit, before tax, is over `per_item_max` |
| quantity | this quantity plus the same product bought this month is over `max_qty_per_product` |
| pre-order | it is a pre-order and `allow_preorders` is false |
| blocked | the item id or name is on the `blocked` list |
| format | no name, a quantity under 1, or a price that is not a positive number |

The month is the calendar month of `--today` (card-snipe passes the release
day, the day the money moves). Shipping can be added with `--shipping`, and a
known checkout total with `--total` replaces the tax estimate.

Tell the user the result in plain words. For a BLOCK give the reason and the
fix: a smaller quantity, a different product, or a rule they may decide to
change themselves.

## Step 3: log what happened

- After a buy: card-snipe's `bought` logs it for you. A buy made outside the
  pack: `log buy ... --amount <receipt total>`. Stores that carry One Piece
  TCG in Japan include Bandai Card Games Store, hobby shops and card shops,
  Amazon.co.jp, Joshin, Bic Camera and suruga-ya; put the real store in
  `--store`.
- After a sale on Mercari: `log sell` with the gross price, then `log fee` for
  the 10% 販売手数料 and `log ship` for the らくらくメルカリ便 label (card-resale
  and card-ship do this when they are used: `resale.py fees --market mercari`,
  `ship.py pack --marketplace mercari`).
- A return: `log refund --amount <what came back>`.

`log` records what already happened. It never blocks, but it warns when a buy
takes the month over the limit.

## Step 4: status

`status` prints this month against the limit and, to date: bought, refunds,
sales, fees, shipping, profit on what was sold (sale price minus the average
cost of those units, fees and shipping) and net cash. Stock still held is not
counted as profit or loss: it is only worth what it sells for.

## Example

Planning two ST-38 Starter Decks (¥1,199 each, release per Bandai's official
JAPANESE site: https://www.onepiece-cardgame.com/products/?subcategory=decks —
check current) with the example config adjusted to yen, on 2 December 2026:

```
PASS  2 x ST-38 Starter Deck at ¥1,199 each (Amazon.co.jp)
  total             ¥2,638 incl. 10% tax (estimate)
  spent this month  ¥0 of ¥30,000 in December 2026
  left after this   ¥27,362
Within your budget. This is a rules check, not a yes: nothing is bought until you say yes.
```

A third deck is blocked by the quantity rule:

```
BLOCK  3 x ST-38 Starter Deck at ¥1,199 each (Amazon.co.jp)
  total             ¥3,957 incl. 10% tax (estimate)
  spent this month  ¥0 of ¥30,000 in December 2026
  left after this   ¥26,043
  - quantity: 3 is over your max of 2 per product
Blocked. Nothing over your limits gets bought. Change the plan or, if you decide to, your rules.
```

## For the other skills

```python
load_config(data_dir) -> dict           # cards/config.json over the defaults; missing file -> defaults
read_ledger(path) -> list of dict       # ledger.csv rows, numbers as floats; missing file -> []
check_purchase(config, ledger, item, today) -> {"verdict", "reasons", "total",
                                               "spent_this_month", "remaining_after", ...}
```

`item` is `{"name", "item_id", "qty", "price_each", "store", "preorder"}`,
optionally `"shipping"` and `"total"` (the real checkout total).

## What it never does

It never buys, sells or lists anything, never raises a limit on its own,
never treats a PASS as the user's yes, and never asks for card numbers or
bank details. A PASS only means the purchase may be shown to the user.

## Fine print

- Not financial advice. This is arithmetic on the user's own numbers. Prices
  fall too, and sealed product does not always sell for more than it cost.
- The tax here is an estimate from one rate in the config (10% 消費税 in Japan).
  The total on the store's checkout screen is the one that counts.
- Nothing is bought or sold without the user's explicit yes in the chat for
  that exact order (item, quantity, store, total).
- One Piece and the One Piece Card Game are trademarks of Eiichiro Oda /
  Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated with
  the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any store
  named.
