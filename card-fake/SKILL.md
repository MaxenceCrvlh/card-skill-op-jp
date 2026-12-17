---
name: card-fake
description: >-
  Fake Spotter. Flags fake One Piece TCG card listings before you pay — most
  often on Mercari Japan, but any listing: scores it 0-100 with every red flag
  and its reason (price far under market, proxy / replica / orica words,
  resealed or weighed packs, off-platform payment such as bank transfer or
  gift cards, brand-new sellers, stock photos, impossible card numbers), checks
  a card number against the real set on the OPTCG API, and walks a card-in-hand
  checklist. Use when the user says "is this fake", "is this listing legit",
  "is this a scam", "check this listing", "is this card real", "does OP01-121
  exist", "the seller wants a bank transfer", or pastes a listing.
argument-hint: "[listing link, text or card number]"
---

# card-fake

The Fake Spotter reads a listing the way a careful buyer would, scores the
risk, and says why. It also checks whether a card number can exist in the
set it claims, and walks the user through checking a card in their hand. It
flags risk. It never certifies a card as real.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

```bash
python3 "${CLAUDE_SKILL_DIR}/fakecheck.py" listing --title "..." --price 18999 --seller-feedback 2 \
    --seller-age-days 9 --text "..." --set OP-01 --name "Shanks"
python3 "${CLAUDE_SKILL_DIR}/fakecheck.py" listing cards/check.json        # the same, from a JSON file
python3 "${CLAUDE_SKILL_DIR}/fakecheck.py" listing --title "... Booster Box" --price 9000 --sealed --ships-from "China"
python3 "${CLAUDE_SKILL_DIR}/fakecheck.py" number "OP01-121" --set OP-01 --name "Yamato"
python3 "${CLAUDE_SKILL_DIR}/fakecheck.py" number 121 --set "Romance Dawn" --json
```

## What it reads and writes

| file | what |
| --- | --- |
| a listing (flags or a JSON file) | title, price, market, seller_feedback, seller_age_days or seller_since, seller_positive_pct, ships_from, sealed, text, stock_photo, set, number, name, cert |
| `cards/prices.csv` | the market price, if `/card-price` has one for that card (`price_jpy` yen rows win over the USD reference) |
| `cards/config.json` | `fake.home_country` (default `US`; set it to `JP` in the Japanese market), for the overseas-sealed flag |
| `cards/cache/optcg/` | OPTCG API set data (7 days) and card data (24 hours) |

It writes only the cache. The OPTCG API is free and needs no key.

## Checking a listing

1. **Read the whole listing.** Title, price in yen, condition, the description,
   the seller's ratings count, percent positive and join date, where it ships
   from, and every message the seller sent. On Mercari, read the page in the
   browser (Claude in Chrome, read only); otherwise ask the user to paste it
   or send screenshots.
2. **Look at the photos yourself.** Are they of this exact copy, front and
   back, in the same place, with real light? Signs of borrowed photos: the
   official scan or an OPTCG API image, a different background per photo,
   watermarks from another shop, the same photo in other listings. If they
   are stock or borrowed, pass `--stock-photo`. Compare the card in the photo
   with the `card_image` the number check prints.
3. **Run the tool** with everything you found. Pass `--set` when the title has
   a card number, so the number and the name are checked against the real set.
   Market comes from `--market`, `cards/prices.csv`, or the card's USD market
   price on the OPTCG API, in that order; compare like with like (manga with
   manga, parallel with parallel, regular with regular, a PSA 10 with PSA 10
   sales). In the JP market the yen rows in `cards/prices.csv` (mercari-sold,
   suruga-ya, card shops) are the better market.
4. **Report** the score, every flag with its reason, and the notes. Then give
   the next step:
   - **high (50+)**: walk away. If the user still wants it, only with real answers first.
   - **medium (20-49)**: ask the seller for photos of this copy next to a note with today's date and their username, a short video tilting the card under light, the back, and the cert number if it is graded. On Mercari, only the in-app chat and in-app payment count.
   - **low (under 20)**: no strong red flags, which is not a guarantee.
5. **Payment, always:** pay through the platform's own checkout with its buyer
   protection — on Mercari that is the in-app payment (メルペイ); the sale is
   only protected while it stays in the app. Never go off-platform (銀行振込 bank
   transfer, PayPay person-to-person, crypto,コンビニ決済 to a stranger, gift
   cards, or "Friends & Family" on any site): that money does not come back.

## Checking a card in hand

Compare it with the OPTCG API image for that number (`number` prints it),
with the official Japanese card list at
https://www.onepiece-cardgame.com/cardlist/, and, best, with a card the user
knows is real from the same set:

- **Text and symbols:** the font, its weight and spacing, the cost, power and
  counter values, the attribute icon, the set id, the illustrator and the
  copyright line. Fakes often get the font or the symbols slightly wrong.
- **Number:** the card code must exist in that set (`number` checks it) and
  match the card's name.
- **Texture and art:** manga and alternate-art printings have a texture you
  can feel and see at an angle; many fakes are smooth and glossy. Parallel
  art is where the money is in One Piece (manga Shanks OP01-120 at ¥153,280
  reference vs the regular at ¥418), so it is faked most.
- **Colours and print:** washed-out or too-dark colours, a back that looks
  off-colour or pale, blurry print on the back.
- **Card stock:** under strong light or a loupe a real card's edge can show a thin dark middle layer. Hard to see, so it is a hint.
- **Light and weight:** shining a phone light through it, or weighing it on a jeweller's scale next to a known-real card, are hints, not proof. Sleeves, holo layers and damp change both.
- **Graded slabs:** look the cert number up on the grader's own site and check the grade, the card and the label match. Look for a cracked or re-glued case.

Never suggest tearing a card to look at its layers (the "rip test"). It
destroys the card, and the card might be real. If it still is not clear, a
grader's authentication or a trusted local card shop can look at it.

## Example: a too-good Shanks manga on Mercari

The number first. One Piece sets have no secret rares: a set's card count is
its distinct card codes, so OP01-121 can exist in OP-01:

```
$ fakecheck.py number "OP01-121" --set OP-01 --name "Yamato"
Romance Dawn (OP-01): set list from the OPTCG API, card codes OP01-001 and up.
OP01-121: VALID
Card at that code: Yamato (Parallel) (SEC, OP01-121)
OPTCG API market (parallel): $100.13 on 2026-12-17 (USD reference; the yen rows in cards/prices.csv are the JP market)
Compare the card in hand with the card_image printed by the check.
Name matches.
```

`OP01-999` in the same set prints `IMPOSSIBLE` (+40): the set stops at its real
card codes. The same number with `--name "Shanks"` flags +35: OP01-121 is
Yamato.

Then a listing: ¥18,999 for the manga Shanks, a seller with 2 ratings who
joined 9 days ago, "銀行振込でもOKです, please message me on LINE":

```
$ fakecheck.py listing listing.json
Risk 100/100: HIGH. Walk away, or get real answers and real photos first.

  +45  price                ¥18,999 is 12% of the ¥153,280 market (OPTCG API market, manga printing, 2026-12-17). Real cards almost never sell this far under market: the most common sign of a fake or a scam.
  +35  payment              asks for off-platform payment ("bank transfer"): off the platform there is no buyer protection
  +15  contact              moves the chat off the platform ("message me"): on Mercari the protection is gone
  +15  seller               the seller has only 2 ratings
  +15  new account          the seller's account is 9 days old
  +10  new seller, big item a ¥153,280 item from a brand-new seller is the classic scam pattern
  (flags add up to 135; the score stops at 100)
```

## What it never does

It never calls a listing or a card genuine, never accuses a seller in public,
never messages or reports a seller without the user's yes, never pays or
buys anything, and never suggests a test that damages a card.

## Fine print

- The weights and price thresholds are judgement calls, written out in the tool's docstring so anyone can check them. A high score is a reason to walk away. A low score is not a guarantee: a good fake in a clean listing scores low.
- The OPTCG API is a free community database (English catalog, USD market prices). Its card counts and names were right for the sets checked here; for a big purchase, check the number against the official JAPANESE card list at www.onepiece-cardgame.com/cardlist/ too.
- Overseas and graded-without-cert flags are soft: plenty of honest sellers ship from abroad or forget the cert number. Set `fake.home_country` to `JP` in `cards/config.json` so the overseas flag compares against Japan.
- Not financial advice. Buy through a platform with buyer protection (on Mercari, in-app payment only), and keep every message.
- One Piece and the One Piece Card Game are trademarks of Eiichiro Oda / Shueisha / Toei Animation / Bandai Namco Entertainment. Not affiliated with the OPTCG API, Mercari, suruga-ya, Japan Post, TCGplayer, eBay or any store named.
