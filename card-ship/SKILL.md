---
name: card-ship
description: >-
  Shipper. Packs and ships every sale in Japan. Picks the method for each One
  Piece card or sealed product you sold on Mercari via らくらくメルカリ便
  (定形外郵便 + 特定記録 for a cheap raw single, レターパックライト/プラス for a card,
  ゆうパック for sealed, 簡易書留 from ¥30,000) — or the eBay / TCGplayer rules
  in the US — prints the packing checklist and a weight estimate, logs every
  sale to ship and flags anything late. It never buys postage. Use when the
  user says "how do I ship this", "pack this card", "it sold, now what",
  "what do I need to ship", "did I ship everything", or after /card-resale
  records a sale.
argument-hint: "[pack --value N --marketplace mercari | log ITEM | shipped ITEM | due | list]"
---

# card-ship

The Shipper takes over when something sells. In Japan that means a sale on
Mercari shipped through らくらくメルカリ便 (Japan Post): the tool works out
which service fits, what to pack it in, and the tracking / 簡易書留 the sale
needs, and keeps the list of sales still to ship. The user buys the label on
Mercari (らくらくメルカリ便 labels are bought in the app); this skill never
buys postage and never touches money.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/ship.py" pack --value 15000 --marketplace mercari                 # a raw card sold on Mercari, ¥15,000
python3 "${CLAUDE_SKILL_DIR}/ship.py" pack --value 180000 --marketplace mercari --cards 1   # ¥180,000: 簡易書留
python3 "${CLAUDE_SKILL_DIR}/ship.py" pack --value 25000 --kind sealed --product booster-box --marketplace mercari
python3 "${CLAUDE_SKILL_DIR}/ship.py" pack --value 300 --graded --marketplace mercari
python3 "${CLAUDE_SKILL_DIR}/ship.py" pack --value 1532.80 --marketplace ebay               # US sale, USD
python3 "${CLAUDE_SKILL_DIR}/ship.py" log OP01-120 --value 15000 --order-ref N --marketplace mercari
python3 "${CLAUDE_SKILL_DIR}/ship.py" shipped OP01-120 --tracking NUMBER [--postage 370]
python3 "${CLAUDE_SKILL_DIR}/ship.py" due
python3 "${CLAUDE_SKILL_DIR}/ship.py" list
```

Every command takes `--dir` (default `cards`), `--json` and `--today YYYY-MM-DD`.

## What it reads and writes

| file | what |
| --- | --- |
| `rules.json` (this folder) | the marketplace and Japan Post rules, with source URLs and the date checked |
| `cards/config.json` | `ship.handling_days` (default 2), `resale.marketplace` (default mercari) |
| `cards/collection.csv` | name, kind and grade of the item (card-collect) |
| `cards/shipments.csv` | `sold_on,item_id,name,order_ref,value,method,signature,insured,tracking,shipped_on,status`; status `to_ship` or `shipped` |
| `cards/ledger.csv` | `shipped --postage` adds a `ship` row with what the label cost |

## The rules

Checked 2026-12-17 on the official pages. They change — Japan Post changes
prices and limits often: check current at post.jp.

**Mercari / らくらくメルカリ便 (Japan Post).** For `--marketplace mercari`,
`--value` is the order total **in yen**:

- **定形外郵便 + 特定記録**: a cheap raw card (1-2 cards, not graded, under
  ~50 g / 1.7 oz packed): max size 23.5 x 12 cm, min 14 x 9 cm, under 1 cm
  thick; 特定記録 adds tracking (~110-120 JPY, check current).
- **レターパックライト / レターパックプラス**: a card that does not fit
  定形外郵便: A4 envelope up to 1 kg (ライト, 370-430 JPY by weight) or up to
  5 kg (プラス, ~600 JPY), tracked and insured.
- **ゆうパック**: sealed product or bigger orders: boxes up to 30 kg, tracked,
  insured to the declared value — declare 高額 cards.
- **簡易書留 / 書留 from ¥30,000**: for cards worth ¥30,000 or more, so Mercari's
  protection holds if the buyer claims non-delivery.
- Shipping is arranged on Mercari via らくらくメルカリ便 (ゆうパック /
  ゆうパケット / レターパック); the label is bought in the Mercari app.
  https://www.post.japanpost.jp/send/
- **eBay standard envelope** (US sales): raw trading cards only, a selling
  price of $20 or less per item (before tax), up to 3 oz, no larger than
  6.125 x 11.5 in, under 0.25 in thick, at most 2 cards in toploaders, no
  graded cards; the label is bought on eBay and has tracking built in.
  https://www.ebay.com/help/selling/shipping-items/setting-shipping-options/ebay-standard-envelope?id=5308
- **eBay signature confirmation** (US): an order of $750 or more (total the
  buyer paid, shipping and tax included) needs it for seller protection.
  https://www.ebay.com/help/policies/member-behavior-policies/signature-confirmation-policy?id=5154
- **TCGplayer** (US): tracking recommended over $20, required over $49.99;
  signature confirmation required for orders of $250 or more.
  https://help.tcgplayer.com/hc/en-us/articles/202366108-How-should-I-ship-my-TCGplayer-orders
- **Packing**: cards: penny sleeve, toploader, team bag, cardboard both sides,
  then envelope or bubble mailer. Graded: slab bag, cardboard, mailer. Sealed:
  factory seal left on, bubble wrap, a box with padding (a booster box goes
  box-in-a-box).
- **Weights** are rough estimates to pick the label weight (a booster box
  ships at about 30 oz packed by this table). Weigh the packed parcel.
- **Due**: a sale must ship within `ship.handling_days` business days
  (Mon-Fri; public holidays are not skipped). Match it to the handling time
  on your listing.

## Steps

1. When /card-resale records a sale, run `log ITEM --value TOTAL --order-ref N
   --marketplace mercari` (TOTAL in yen for Mercari; USD for eBay/TCGplayer).
2. `pack --value TOTAL --marketplace mercari` (with `--kind sealed --product ...`
   or `--graded` or `--cards N`) and walk the user through the checklist.
3. The user buys the label themselves in the Mercari app (らくらくメルカリ便),
   on the marketplace, or at Japan Post, with 簡易書留 / signature confirmation
   when the tool says so. If they want help, Claude can fill the form in their
   own browser and stops at the pay button: the user presses it. Even a yes in
   the chat does not make Claude pay for postage. Claude never enters payment
   details.
4. `shipped ITEM --tracking NUMBER --postage COST`. Remind the user to add the
   tracking number to the order on Mercari.
5. Daily or weekly: `due`. Anything OVERDUE goes to the top of the user's list.

## Example

A real run: the example manga Shanks (OP01-120) sold on Mercari for ¥230,000
on 2026-12-15 (card-resale; the OPTCG API USD reference on 2026-12-17 was
$1,532.80). The order number, tracking number and the ¥370 label are made up.

```
$ ship.py pack --value 230000 --marketplace mercari
Pack: card, order total ¥230,000, selling on Mercari (JP, らくらくメルカリ便)
Method: レターパックライト or レターパックプラス (tracked, insured), 簡易書留
  書留/簡易書留: high-value card at ¥30,000 or more, protect against non-delivery claims
  定形外郵便: no (over the weight/value for a plain tracked envelope)
Checklist:
  [ ] penny sleeve
  [ ] toploader
  [ ] team bag over the toploader (no tape on the card or sleeve)
  [ ] cardboard on both sides
  [ ] bubble mailer
  [ ] packing slip inside
  [ ] 簡易書留 added to the label (らくらくメルカリ便)
  [ ] no value written on the outside
Weight estimate: about 1.5 oz packed. Weigh it before you buy the label.
Insurance: レターパック/ゆうパック include insurance; declare the value.
You buy the label in the Mercari app; this tool never buys postage.

$ ship.py log OP01-120 --value 230000 --order-ref M-EXAMPLE-1 --marketplace mercari
Logged: OP01-120 Shanks, order M-EXAMPLE-1, ¥230,000, sold 2026-12-15. Ship by 2026-12-17 (2 business days).

$ ship.py due --today 2026-12-16
To ship, as of 2026-12-16 (handling time 2 business days):
  [due] OP01-120 Shanks, order M-EXAMPLE-1, sold 2026-12-15, ship by 2026-12-17
      レターパックライト or レターパックプラス (tracked, insured), 簡易書留

$ ship.py shipped OP01-120 --tracking EXAMPLE-TRACKING-1 --postage 370
Shipped: OP01-120, order M-EXAMPLE-1, tracking EXAMPLE-TRACKING-1, on 2026-12-16.
This one needs 簡易書留: check the label has it.
Logged postage ¥370 to cards/ledger.csv.
```

Left unshipped, `due --today 2026-12-21` would have shown
`[OVERDUE, 2 business days late]` for it.

A ¥2,500 Doflamingo (OP01-060, regular printing) instead fits 定形外郵便 +
特定記録: one toploader card in a plain envelope, under 50 g, tracked label in the
Mercari app (~110-120 JPY that day).

## What it never does

- Never buys postage, never prints or pays for a label, never enters payment details.
- Never suggests writing the value on the outside of the parcel.
- Never marks a tracked sale shipped without a tracking number.
- Never tells the user to skip the 簡易書留/書留 or signature confirmation the marketplace requires.

## Fine print

The rules are Japan Post's and the marketplaces' own, read on 2026-12-17; they
change, so check current (post.jp, mercari.com/jp, ebay.com, help.tcgplayer.com).
Seller protection is decided by the marketplace, not by this tool. Insurance is
the user's call. Not financial advice. One Piece and the One Piece Card Game
are trademarks of Eiichiro Oda / Shueisha / Toei Animation / Bandai Namco
Entertainment. Not affiliated with the OPTCG API, Mercari, suruga-ya, Japan
Post, TCGplayer, eBay or any store named.
