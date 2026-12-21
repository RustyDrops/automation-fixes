# Etsy search position tracker

## The pain
A UK Etsy seller with 271 listings and 6,000+ sales could not find her
own products in search. Etsy support told her everything was active and
to change her keywords, even though her keywords are literally the
products she sells. She had no way to see where she actually ranks, or
whether a change moves her.

## Who it helps
Etsy sellers who sell across countries, especially anyone whose home
market is not the US. Also any seller who has been told "just fix your
keywords" and wants evidence before changing anything.

## Before and after
- Before: search your own keywords, scroll a few pages, guess. Support
  gives generic advice. You change titles that were never the problem.
- After: record one full check per keyword per country (signed out,
  that country's locale, full pages of 60), and the tracker keeps the
  history, names the locale gap, and flags drops or gains after you
  change something like a shipping profile. A check takes a few
  minutes; the comparing is automatic.

## What it does
1. You (or your AI assistant, in a browser set to each country) search
   each keyword and note the positions where your listings appear.
2. You put those positions in a small JSON file, one entry per keyword
   and country.
3. The tracker prints where you stand, flags the pattern that means
   "locale and shipping, not keywords," saves the run to a history
   file, and on the next run reports what moved: up, down, newly
   appeared, or fell out entirely.

Positions are recorded rather than scraped on purpose: Etsy results
depend on the viewer's country and shipping destination, and Etsy
blocks most automated scraping. A recorded check is what a real buyer
in that country sees.

## What you need
Python 3, nothing else. No accounts, no keys, no secrets. The example
in `examples/` is a real recorded run with the shop name removed.

## Worked example
Real run, recorded 2026-12-21, shop name removed. The seller is a UK
Star Seller. Full pages of 60, signed out, "Most relevant" sorting:

```
Shop: ExampleShop   Checked: 2026-12-21

US  "macrame rainbow": 2 of yours in the top 180, best #20, 1 on page 1. Positions: 20, 163
US  "rainbow cake topper": NONE of yours in the top 180.
UK  "macrame rainbow": 13 of yours in the top 120, best #6, 10 on page 1. Positions: 6, 11, 12, 15, 21, 22, 26, 32, 49, 51, 84, 97, 102

Locale gap:
  - "macrame rainbow": 10 of yours on page 1 in UK (best #6), but only 1 on page 1 in US (best #20). That pattern points at locale and shipping cost, not keywords.
```

She was never invisible and her keywords were never wrong. She owns
page 1 at home and is nearly absent in the US, most likely because US
buyers see international shipping prices and Etsy boosts low-cost US
shipping. The fix to test is a US shipping profile with the cost
reduced or built into the price, then re-run the tracker to see if US
positions move.

Run it yourself:

```
python3 etsy_position_tracker.py examples/check-2026-12-21.json
python3 etsy_position_tracker.py --self-test
```

## Run it with an AI assistant
You do not need to read code. Paste this page's link into Muse or any AI assistant and say "Run this for my shop" with your shop name and your main keywords. The assistant does the rest with you. New to Muse? Our invite code is **EDVDHI** (in the app: Settings, Redeem referral code, in your first 48 hours; on muse.ai: Settings, General, Usage).
