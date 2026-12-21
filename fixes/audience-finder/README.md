# Audience finder

## The pain
In her words, from her post: five months live, a few sales, and she
cannot tell if the problem is pricing, products, website, or
marketing. Underneath all four guesses sits the one she had not
tested: she did not know where her buyers actually are, so every post
went into the void and she judged the product by the silence.

## Who it helps
Small handmade and product sellers who post into the void because
they never mapped where their audience gathers. Especially sellers
whose buyers gather in occasion moments (gifts, weddings, thank yous)
rather than around product keywords.

## Before and after
- Before: post the product, hope the algorithm delivers it to buyers,
  hear nothing, and start doubting the price, the product, and the
  shop itself.
- After: one scan shows you the actual threads where buyers are
  asking right now, the accounts they gather around, the exact words
  they type, and how much of your keyword space is just other sellers
  selling. You answer real asks first, and fix marketing before you
  touch pricing.

## What it does
1. You write a small JSON file: your product type, and 3 to 6 buyer
   keywords, the words buyers type ("beaded bracelet", "gift for
   mom", "bridesmaid jewelry"). Your own handles are optional and are
   only used to filter your own posts out of the results.
2. The tool scans Threads search for each keyword three ways: as
   typed, and in two ask shaped variants ("looking for ..." and
   "who makes ..."), because sellers flood the plain keyword results
   while real buyers phrase posts as asks. It pages through results
   with the search cursor instead of taking the first screen.
3. It classifies every post it pulled: buyer signals (a real person
   asking for, gifting, or hunting this kind of product), fellow
   sellers (including ads that borrow buyer words, caught by shop
   talk, links, and prices), and everything else.
4. It writes a ranked markdown report: the top buyer signal threads
   to answer with links, gathering spots split into buyers/askers
   versus fellow sellers with follower counts, the exact phrases
   buyers used most, a first moves list, and an off Threads checklist
   (Pinterest, Facebook groups, Reddit, local markets) to record by
   hand.

## What you need
Python 3 and access to Threads search through threads-cli. No keys
or secrets are stored in any file here. Off Threads spots cannot be
scanned by this tool, so the report carries them as a guided
checklist of recorded checks, clearly labeled. Same honesty rule as
the Etsy position tracker: the report only claims data the scan
actually pulled, and says so in its honesty note.

## Worked example
Real run, 2026-12-21, for a handmade beaded jewelry seller (name
removed). Keywords: beaded jewelry, beaded bracelet, gift for mom,
bridesmaid jewelry, handmade jewelry gift. Full report and raw
results are in `examples/`.

```
Posts scanned: 229  ·  Buyer signals: 3  ·  Seller spots: 48

What this scan actually shows: only 3 clear buyer asks surfaced in
224 classified posts, while 50 were fellow sellers selling. On
Threads, product keywords are a seller echo chamber. Buyers show up
in occasion moments.

Top buyer signals the scan found:
1. A Christmas shopper asking the room for gift ideas for his
   partner ("I need some ideas of what to get her"), 2 replies.
2. A shopper asking for affordable Christmas gift ideas for moms,
   84 replies: a live thread a gift seller can answer helpfully.
3. A gift shop looking for a maker of a special customized gift for
   a customer, found only by the ask shaped "who makes" search.

Exact phrases buyers used most: "i am looking for", "looking for",
"gift for my", "i need some ideas".
```

The advice that falls out of the run: her problem is not proven to
be pricing or product at all. Almost nobody who buys beaded jewelry
is waiting inside product keyword search on Threads; they appear
when an occasion hits. Answer the live ask threads, open posts with
the words buyers type, and work the off Threads checklist (gift
groups, wedding groups, Pinterest boards, local markets) where the
occasion moments actually gather.

Run it yourself:

```
python3 audience_finder.py examples/input-beaded-jewelry.json \
  --out report.md --raw results.json \
  --exclude-usernames yourhandle
python3 audience_finder.py --self-test
```

Your own handle goes in `--exclude-usernames` (and optionally in the
input file) so your posts and the account running the scan never
show up as your own audience.
