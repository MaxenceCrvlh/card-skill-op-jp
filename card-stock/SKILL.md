---
name: card-stock
description: >-
  Stock Finder. Finds where One Piece TCG products are available in Japan:
  checks each product page on your watch list (Bandai Card Games Store,
  Amazon.co.jp, Joshin, Bic Camera, suruga-ya, hobby and card shops) once and
  politely, reads the store's own schema.org availability and price in yen,
  and flags anything that just came in stock or opened for pre-order. Pages
  that block robots are read by Claude in your own browser, read only. Use
  when the user says "where can I buy it", "is it in stock", "check stock",
  "watch this product", "tell me when it drops", "find it in stores", or
  after /card-scout finds a drop.
argument-hint: "[check | add | mark]"
---

# card-stock

The Stock Finder answers one question per product page: can you buy it there
right now, and for how much. It asks each store once per run, reads what the
store itself publishes on the page, and never fights a store that says no.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/stock.py" add --drop op19-booster-box --store "Amazon.co.jp" --url URL [--max-price 11980]
python3 "${CLAUDE_SKILL_DIR}/stock.py" check            # one GET per watched page -> cards/stock.json
python3 "${CLAUDE_SKILL_DIR}/stock.py" show             # the last results, no network
python3 "${CLAUDE_SKILL_DIR}/stock.py" mark URL in_stock --price 12980   # what Claude read in your browser
python3 "${CLAUDE_SKILL_DIR}/stock.py" parse page.html --url URL       # a page saved from the browser
```

## What it reads and writes

| file | what |
| --- | --- |
| `cards/drops.json` | upcoming drops from card-scout (names, price) |
| `cards/watch.json` | the product pages to check: `drop_id, name, store, url, max_price` |
| `cards/config.json` | `stores.min_minutes_between_checks` (default 5), `stores.check_every_minutes` (default 10) |
| `cards/stock.json` | the results: `url, store, name, drop_id, status, price, checked_at, http, via` |

## Step 1: build the watch list from the drops

For each drop the user cares about in `cards/drops.json`, find its product
page at the stores they buy from in Japan: Bandai Card Games Store, hobby shops
and card shops, Amazon.co.jp, Joshin, Bic Camera, suruga-ya (many run clean
storefronts that publish availability). Release dates and product codes
(【OP-19】 etc., in full-width brackets, with `<time datetime>`) come from
Bandai's official JAPANESE site, https://www.onepiece-cardgame.com/products/
(`?subcategory=boosters|decks|others`) and /news/ — Japanese release dates run
ahead of the English ones (OP-19: JP 2027-02-27, EN 2027-03-05; OP-18: JP
2026-11-21, EN 2026-11-20). Search the store's site, or the web for the
product name plus the store. Use the product page itself, never a search or
category page. Before a product is listed, there is no page yet: add it when
it appears.

```bash
python3 "${CLAUDE_SKILL_DIR}/stock.py" add --drop op19-booster-box --store "Amazon.co.jp" --url URL
```

`--max-price` defaults to the drop's price. Keep it there: marketplace listings
(Amazon third-party sellers and others) often sit above it, and a NEW line for
one of those says "(over your max)".

## Step 2: check

```bash
python3 "${CLAUDE_SKILL_DIR}/stock.py" check
```

For each page, in order: JSON-LD (`Product`, `ProductGroup` with
`hasVariant`, or a bare `Offer`; `offers` as one offer, a list or an
`AggregateOffer`, also inside `@graph`), then microdata
(`itemprop="availability"`), then nothing, which is `unknown`.

| schema.org says | status |
| --- | --- |
| InStock, LimitedAvailability, OnlineOnly, InStoreOnly | `in_stock` |
| PreOrder, PreSale | `preorder` |
| BackOrder, MadeToOrder | `backorder` |
| OutOfStock, SoldOut, Discontinued | `out_of_stock` |
| nothing readable, blocked, no answer | `unknown` |

`via` says where the status came from: `json-ld`, `microdata`, `text` (the
page had no schema.org availability, or did not load; see the note),
`blocked` (HTTP 403 or 429, or a CAPTCHA, "Robot or human?" or challenge
page) or `browser` (Claude read it in your browser).

Tell the user the table in plain words. Lead with any `NEW:` line: something
that just came in stock or opened for pre-order. Then hand over to
`/card-snipe` for anything they want to buy.

## Step 3: unknown and blocked pages, in the user's own browser

A store that blocks scripts, or builds its page with JavaScript, gets
`unknown`. Claude never works around that: no retries, no other user agents,
no proxies, no CAPTCHA solving. Instead, with Claude in Chrome, Claude opens
the page in the user's own browser, reads it (the button says カートに入れる,
現在お取り扱いできません, or 予約受付中, and the price in yen), clicks nothing, and
records it:

```bash
python3 "${CLAUDE_SKILL_DIR}/stock.py" mark URL out_of_stock --price 11980
```

If the page in the browser shows a CAPTCHA, leave it to the user.

## How often

`check` refuses to fetch a page again within `stores.min_minutes_between_checks`
(5 minutes in the example config) unless you pass `--force`, waits 2 seconds
between requests, and stops asking a store for the rest of the run after a
403, a 429, a robot check or no answer. For a schedule, run `check` every
`stores.check_every_minutes` (10 by default) from a scheduled task, on a
short list of pages. Store terms of use vary and some forbid automated
access: read them, keep the list short and the interval sane, and use the
browser for any store that says no.

## Example

A real run on 17 December 2026 at 21:33 (JST), six product pages, one GET each:

```
STORE                  ITEM                                          STATUS        PRICE     VIA        CHECKED
Bandai Card Games Store  OP-19 Booster Box                           out_of_stock  ¥11,980   json-ld    21:33
Amazon.co.jp           OP-19 Booster Box                           in_stock      ¥12,980   json-ld    21:33
Joshin web             OP-18 The Dominance of God Booster Box      unknown                 text       21:33
Bic Camera             ST-38 Starter Deck                          unknown                 text       21:33
suruga-ya              OP-18 The Dominance of God Booster Box      out_of_stock  ¥12,400   microdata  21:33
Card shop (Shopify)    EB-06 Booster Pack                          unknown                 blocked    21:33
  Joshin web: no answer: The read operation timed out
  Bic Camera: no schema.org availability on the page: check it in your browser
  Card shop: HTTP 429: the store refused this request; check it in your browser
NEW: in stock  OP-19 Booster Box at Amazon.co.jp, ¥12,980  https://www.amazon.co.jp/dp/...
3 unknown: Claude reads those pages in your own browser (read only), then stock.py mark.
```

Bandai Card Games Store and Amazon.co.jp publish JSON-LD, suruga-ya publishes
microdata. Joshin did not answer a script within 20 seconds, Bic Camera builds
its page with JavaScript, and the Shopify card shop answered 429: those three
are for the browser. The Amazon.co.jp offer was in stock at ¥12,980: read the
page before calling that a deal (OP-19 releases in Japan on 2027-02-27 per
www.onepiece-cardgame.com, so an in-stock box this early is almost certainly a
third-party marketplace listing above the ¥11,980 price).

## What it never does

- Never buys, adds to cart or clicks anything. It reads.
- Never retries around a block, rotates user agents or IPs, solves or skips a
  CAPTCHA, or hides who it is (User-Agent `card-skill-op/1.0`).
- Never checks a page more often than the interval allows.

## Fine print

- Not financial advice. In stock on a page is not a promise you will get one:
  popular drops sell out in seconds and pages can lag behind the store.
- Prices are what the page says at that moment, in yen, including third-party sellers.
- Nothing is bought or sold without the user's explicit yes in the chat for
  that exact order. Buying is `/card-snipe`, with `/card-budget`'s check first.
- One Piece and the One Piece Card Game are trademarks of Eiichiro Oda / Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated with the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any store named.
