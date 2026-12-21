#!/usr/bin/env python3
"""Audience finder.

Finds where a small seller's buyers actually gather on Threads, instead
of guessing. For each buyer keyword (the words buyers type), it scans
recent Threads search results and separates the gold from the noise:

  BUYER SIGNALS: posts where a real person is asking for, gifting, or
  hunting this kind of product. Those threads are warm leads.
  GATHERING SPOTS: accounts that recur in the niche, split into
  buyers/askers (show up, answer, be helpful) and fellow sellers
  (watch and learn, never pitch).

Off Threads spots (Pinterest, Facebook groups, Reddit, local markets)
cannot be scanned from here, so the report carries them as a guided
checklist of recorded checks, clearly labeled. Same honesty rule as
the Etsy position tracker: the report only claims data the scan
actually pulled. Anything not pulled is a blank to fill in by hand.

Input file (JSON):
{
  "seller": {"product_type": "handmade beaded jewelry",
             "handles": {"threads": "optional, used only to filter
                          the seller's own posts out of the results"}},
  "keywords": ["beaded jewelry", "beaded bracelet", "gift for mom"],
  "date": "2026-12-21"
}

Usage:
  python3 audience_finder.py input.json [--out report.md]
                                        [--raw results.json]
                                        [--per-keyword 30]
                                        [--account-id 17841472677744504]
                                        [--exclude-usernames a,b]
  python3 audience_finder.py --self-test
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

CLI = "/opt/hatch/bin/threads-cli"
DEFAULT_ACCOUNT = "17841472677744504"

STRONG_BUYER_PHRASES = [
    "help me find", "i'm looking for", "i am looking for", "im looking for",
    "where can i find", "where can i buy", "where do i find",
    "who makes", "who sells", "does anyone sell", "does anyone make",
    "any recommendations", "recommendations for a", "in search of",
    "i want to buy", "looking to buy", "i need a gift", "need gift ideas",
    "anyone know where", "searching for a", "where did you get",
    "suggestions for a", "i need some ideas", "need some ideas",
    "i need ideas", "any ideas for",
]
WEAK_BUYER_PHRASES = [
    "looking for", "gift for my", "gift for mom", "gift for her", "buying a gift",
    "want one", "iso ", "for my mom", "for my wife", "for my daughter",
    "for my sister", "for my bridesmaids", "my bridesmaids", "birthday gift",
    "christmas gift", "anniversary gift", "ideas for", "shopping for",
    "hunt for", "on the hunt",
]
BUYER_PHRASES = STRONG_BUYER_PHRASES + WEAK_BUYER_PHRASES
SELLER_PHRASES = [
    "my shop", "link in bio", "available now", "dm to order", "dm me to order",
    "shop now", "order now", "for sale", "etsy.com", "use code", "% off",
    "free shipping", "just listed", "new listing", "restocked", "shop update",
    "message me to", "comment to claim", "claim yours", "price is", "handmade by me",
    "i made", "i make", "my latest", "check out my", "check them out", "visit my",
    "in stock", "orders", "hand-delivering", "delivering", "pickup",
    "start a free", "this is the one i'd want", "ready for pickup",
    "with code", "shop at", "recommend checking out", "send this to someone",
    "new items are at", "would recommend checking out",
    "send me a dm", "dm me", "taking orders", "take orders", "more orders",
    "available in my", "currently available", "in my studio", "my studio",
]


def classify(text):
    """Score one post. Returns (kind, score, matched_buyer_phrases).

    Seller ads love to borrow buyer words ("still looking for a gift?
    buy ours"), so a bare phrase like "gift for mom" in a promo is not
    a buyer signal. A post counts as a buyer signal only when a person
    is actually asking: a strong asking phrase, or several buyer
    phrases with a real question and no sales link or shop talk.
    """
    low = " " + text.lower().replace("’", "'") + " "
    strong = [p for p in STRONG_BUYER_PHRASES if p in low]
    weak = [p for p in WEAK_BUYER_PHRASES if p in low]
    seller_hits = [p for p in SELLER_PHRASES if p in low]
    has_link = ("http" in low or ".com" in low or ".co " in low)
    has_price = bool(re.search(r"\$\s?\d", text))
    seller_score = (len(seller_hits) + (2 if has_link else 0)
                    + (3 if has_price else 0))
    score = 3 * len(strong) + len(weak) - seller_score
    if "?" in text:
        score += 1
    if text.count("#") >= 5:
        score -= 1  # hashtag walls are usually sellers broadcasting
    if strong and seller_score < 2 and score >= 3:
        kind = "buyer"
    elif len(weak) >= 2 and "?" in text and not has_link and seller_score < 1:
        kind = "buyer"
    elif seller_score >= 2:
        kind = "seller"
    else:
        kind = "other"
    return kind, score, strong + weak


def parse_search(raw):
    """Pull post dicts out of one threads-cli search response."""
    posts = []
    try:
        edges = raw["data"]["searchResults"]["edges"]
    except (KeyError, TypeError):
        return posts
    for edge in edges:
        try:
            items = edge["node"]["thread"]["thread_items"]
        except (KeyError, TypeError):
            continue
        for item in items:
            p = item.get("post") or {}
            user = p.get("user") or {}
            caption = (p.get("caption") or {}).get("text") or ""
            info = p.get("text_post_app_info") or {}
            posts.append({
                "username": user.get("username") or "",
                "text": caption.strip(),
                "url": p.get("url") or "",
                "likes": p.get("like_count") or 0,
                "replies": info.get("direct_reply_count") or 0,
                "reposts": info.get("repost_count") or 0,
            })
    return posts


def scan_threads(keywords, per_keyword, account_id, max_pages=6):
    """Run threads-cli search per keyword, paging with the cursor.

    One search page returns only a couple of threads, so this follows
    page_info.end_cursor until per_keyword posts are collected for the
    keyword or the results run out. Each keyword is searched twice:
    as typed, and in an ask shaped variant ("looking for <keyword>"),
    because sellers flood the plain keyword results while real buyers
    phrase posts as asks. The variant is capped at half the posts.
    Returns (posts, errors).
    """
    queries = []
    for kw in keywords:
        queries.append((kw, kw, per_keyword))
        queries.append((kw, f"looking for {kw}",
                        max(10, per_keyword // 2)))
        queries.append((kw, f"who makes {kw}",
                        max(10, per_keyword // 2)))
    all_posts, errors = [], []
    seen = set()
    for kw, query, cap in queries:
        cursor, got = None, 0
        for _ in range(max_pages):
            if got >= cap:
                break
            cmd = [CLI, "search", "--account-id", account_id,
                   "--query", query, "--first", "30"]
            if cursor:
                cmd += ["--after", cursor]
            try:
                out = subprocess.run(cmd, capture_output=True, text=True,
                                     timeout=120)
                raw = json.loads(out.stdout)
            except Exception as e:  # network, CLI, or JSON failure
                errors.append(f"{kw}: {e}")
                break
            page_posts = parse_search(raw)
            if not page_posts:
                break
            for post in page_posts:
                key = post["url"] or (post["username"], post["text"][:60])
                if key in seen:
                    continue
                seen.add(key)
                post["keyword"] = kw
                post["query"] = query
                all_posts.append(post)
                got += 1
            info = (raw.get("data", {}).get("searchResults", {})
                    .get("page_info") or {})
            if not info.get("has_next_page") or not info.get("end_cursor"):
                break
            cursor = info["end_cursor"]
    return all_posts, errors


def fetch_followers(usernames, account_id):
    """Follower counts for a short list of accounts. {} on any failure."""
    counts = {}
    for name in usernames:
        cmd = [CLI, "user-profile", "--account-id", account_id,
               "--username", name]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True,
                                 timeout=60)
            prof = json.loads(out.stdout)["profiles"][0]
            counts[name] = prof.get("follower_count")
        except Exception:
            counts[name] = None
    return counts


def analyze(posts, exclude):
    """Classify posts, rank buyer signals, aggregate gathering spots."""
    signals, spots = [], {}
    phrase_counter = Counter()
    for post in posts:
        if post["username"].lower() in exclude:
            continue
        kind, score, hits = classify(post["text"])
        post = dict(post, kind=kind, score=score, buyer_phrases=hits)
        if kind == "buyer":
            signals.append(post)
            phrase_counter.update(hits)
        agg = spots.setdefault(post["username"], {
            "username": post["username"], "posts": 0, "buyer": 0,
            "seller": 0, "other": 0, "likes": 0, "replies": 0,
            "sample_url": post["url"], "keywords": set(),
        })
        agg["posts"] += 1
        agg[kind] += 1
        agg["likes"] += post["likes"]
        agg["replies"] += post["replies"]
        agg["keywords"].add(post["keyword"])
    signals.sort(key=lambda p: (p["score"], p["replies"], p["likes"]),
                 reverse=True)
    for agg in spots.values():
        agg["keywords"] = sorted(agg["keywords"])
        agg["type"] = ("buyer" if agg["buyer"] > agg["seller"]
                       else "seller" if agg["seller"] > 0 else "other")
        agg["spot_score"] = (agg["posts"] * 3 + agg["replies"] * 2
                             + agg["likes"])
    buyer_spots = sorted((a for a in spots.values() if a["type"] == "buyer"),
                         key=lambda a: a["spot_score"], reverse=True)
    seller_spots = sorted((a for a in spots.values() if a["type"] == "seller"),
                          key=lambda a: a["spot_score"], reverse=True)
    counts = Counter()
    for agg in spots.values():
        counts["buyer"] += agg["buyer"]
        counts["seller"] += agg["seller"]
        counts["other"] += agg["other"]
    return signals, buyer_spots, seller_spots, phrase_counter, counts


def excerpt(text, limit=180):
    # Quoted posts keep their words, but long dashes become plain
    # hyphens so reports stay in the house no-long-dash style.
    flat = " ".join(text.split()).replace("—", "-").replace("–", "-")
    return flat if len(flat) <= limit else flat[:limit - 1] + "…"


OFF_THREADS_CHECKLIST = [
    ("Pinterest", "Search your buyer keywords. Are buyers saving this kind "
     "of product? Note the top boards and group boards, and the exact "
     "words in the pin titles."),
    ("Facebook groups", "Search groups for your product type plus words "
     "like gifts, moms, weddings, handmade. Note group names, member "
     "counts, and whether sellers may post or only answer."),
    ("Reddit", "Check r/Gifts, r/GiftIdeas, and any subreddit for your "
     "occasion (weddings, moms, teachers). Note how often people ask "
     "for this product and what the top answers link to."),
    ("Local markets", "List the craft fairs, school markets, and church "
     "bazaars within driving distance this season, with table fees and "
     "application deadlines."),
    ("Instagram", "Search your buyer keywords as hashtags. Note which "
     "accounts buyers tag when they show off a purchase like yours."),
]


def build_report(data, signals, buyer_spots, seller_spots, phrases,
                 scanned_count, errors, followers, counts=None):
    s = data["seller"]
    lines = [f'# Audience finder report: {s["product_type"]}', ""]
    lines.append(f'Date: {data["date"]}  ·  Keywords scanned on Threads: '
                 + ", ".join(f'"{k}"' for k in data["keywords"]))
    lines.append(f"Posts pulled and classified: {scanned_count} "
                 "(Threads search only; see the honesty note at the end).")
    lines.append("")
    if counts:
        total = sum(counts.values()) or 1
        if counts["buyer"] <= max(3, total // 20):
            lines.append("## What this scan actually shows")
            lines.append("")
            lines.append(
                f"Only {counts['buyer']} clear buyer ask(s) surfaced in "
                f"{total} classified posts, while {counts['seller']} "
                "were fellow sellers selling. That is the finding: on "
                "Threads, product keywords are a seller echo chamber. "
                "Buyers show up in occasion moments (a gift to find, a "
                "wedding to dress, a person to thank), which is why this "
                "tool also runs ask shaped searches and why the off "
                "Threads checklist below matters as much as the scan.")
            lines.append("")
    lines.append("## Top buyer signals: threads to answer")
    lines.append("")
    if signals:
        for i, p in enumerate(signals[:10], 1):
            lines.append(f'{i}. **@{p["username"]}** (score {p["score"]}, '
                         f'{p["replies"]} replies, {p["likes"]} likes)')
            lines.append(f'   "{excerpt(p["text"])}"')
            found = (f'Found under "{p["keyword"]}".'
                     if p.get("query", p["keyword"]) == p["keyword"]
                     else f'Found via the ask shaped search '
                          f'"{p["query"]}" for "{p["keyword"]}".')
            lines.append(f'   Why: typed buyer words: '
                         + ", ".join(p["buyer_phrases"][:4])
                         + f'. {found}')
            lines.append(f'   Link: {p["url"]}')
    else:
        lines.append("No clear buyer signal posts in this scan. Widen the "
                     "keywords toward occasions and recipients, and rescan.")
    lines.append("")
    lines.append("## Gathering spots on Threads")
    lines.append("")
    lines.append("### Buyers and askers (show up, answer, be helpful)")
    lines.append("")
    if buyer_spots:
        for a in buyer_spots[:8]:
            fc = followers.get(a["username"])
            fcs = f"{fc} followers" if fc is not None else "followers not fetched"
            lines.append(f'- **@{a["username"]}** ({fcs}): {a["posts"]} post(s) '
                         f'in this scan, {a["buyer"]} of them asking or buying. '
                         f'Sample: {a["sample_url"]}')
    else:
        lines.append("- None stood out in this scan.")
    lines.append("")
    lines.append("### Fellow sellers (watch and learn, do not pitch)")
    lines.append("")
    if seller_spots:
        for a in seller_spots[:8]:
            fc = followers.get(a["username"])
            fcs = f"{fc} followers" if fc is not None else "followers not fetched"
            lines.append(f'- **@{a["username"]}** ({fcs}): {a["posts"]} post(s) '
                         f'in this scan. Watch what gets replies. '
                         f'Sample: {a["sample_url"]}')
    else:
        lines.append("- None stood out in this scan.")
    lines.append("")
    lines.append("## Exact phrases buyers used most in this scan")
    lines.append("")
    if phrases:
        for phrase, n in phrases.most_common(10):
            lines.append(f'- "{phrase}" × {n}')
        lines.append("")
        lines.append("Use these words in your own post openers and titles. "
                     "They are the words buyers already type.")
    else:
        lines.append("- No buyer phrases captured in this scan.")
    lines.append("")
    lines.append("## Off Threads spots: recorded checks (fill in by hand)")
    lines.append("")
    lines.append("These cannot be scanned by this tool. Each line is a "
                 "check to record yourself, not data the tool pulled.")
    lines.append("")
    for name, how in OFF_THREADS_CHECKLIST:
        lines.append(f"- [ ] **{name}:** {how} Result: ___")
    lines.append("")
    lines.append("## First moves")
    lines.append("")
    top3 = signals[:3]
    if top3:
        lines.append("1. Answer these threads today, helpfully, with no "
                     "hard sell:")
        for p in top3:
            lines.append(f'   - @{p["username"]}: {p["url"]}')
    if buyer_spots:
        names = ", ".join("@" + a["username"] for a in buyer_spots[:3])
        lines.append(f"2. Follow and show up where these buyers gather: {names}.")
    if seller_spots:
        names = ", ".join("@" + a["username"] for a in seller_spots[:3])
        lines.append(f"3. Study these fellow sellers for what gets replies: "
                     f"{names}. Learn, never copy, never pitch in their threads.")
    if phrases:
        top_phrases = ", ".join(f'"{p}"' for p, _ in phrases.most_common(3))
        lines.append(f"4. Write your next three posts opening with buyer "
                     f"words from this scan: {top_phrases}.")
    lines.append("5. Work the off Threads checklist above, one line a day, "
                 "and record what you find.")
    lines.append("")
    lines.append("## Honesty note")
    lines.append("")
    lines.append(f"This report is built only from the {scanned_count} posts "
                 "the Threads scan actually returned for the keywords "
                 "above, classified by the buyer and seller phrases in "
                 "those posts. Follower counts were fetched from public "
                 "profiles for the top gathering spots only, and are "
                 "marked where a fetch failed. The off Threads section "
                 "is a checklist of checks to record by hand; the tool "
                 "did not pull any data from those platforms.")
    if errors:
        lines.append("")
        lines.append("Scan errors (keyword returned nothing usable): "
                     + "; ".join(errors))
    return "\n".join(lines) + "\n"


def run(data, per_keyword=30, account_id=DEFAULT_ACCOUNT, extra_exclude=(),
        sample_posts=None, fetch=True):
    exclude = {u.lower().lstrip("@") for u in extra_exclude}
    own = ((data.get("seller") or {}).get("handles") or {}).get("threads")
    if own:
        exclude.add(own.lower().lstrip("@"))
    if sample_posts is not None:
        posts, errors = list(sample_posts), []
    else:
        posts, errors = scan_threads(data["keywords"], per_keyword, account_id)
    signals, buyer_spots, seller_spots, phrases, counts = analyze(posts, exclude)
    followers = {}
    if fetch:
        top = [a["username"] for a in (buyer_spots[:5] + seller_spots[:5])]
        if top:
            followers = fetch_followers(top, account_id)
    report = build_report(data, signals, buyer_spots, seller_spots, phrases,
                          len(posts), errors, followers, counts)
    raw = {
        "date": data["date"], "product_type": data["seller"]["product_type"],
        "keywords": data["keywords"], "posts_scanned": len(posts),
        "scan_errors": errors,
        "buyer_signals": [{k: p[k] for k in
                           ("username", "url", "score", "likes", "replies",
                            "keyword", "buyer_phrases")} |
                          {"text": excerpt(p["text"], 300),
                           "query": p.get("query", p["keyword"])}
                          for p in signals],
        "buyer_spots": [{**a, "followers": followers.get(a["username"])}
                        for a in buyer_spots],
        "seller_spots": [{**a, "followers": followers.get(a["username"])}
                         for a in seller_spots],
        "buyer_phrases": phrases.most_common(15),
    }
    return report, raw


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input_file", nargs="?", help="JSON input file")
    parser.add_argument("--out", help="report markdown path")
    parser.add_argument("--raw", help="raw results JSON path")
    parser.add_argument("--per-keyword", type=int, default=30)
    parser.add_argument("--account-id", default=DEFAULT_ACCOUNT)
    parser.add_argument("--exclude-usernames", default="",
                        help="comma separated usernames to scrub from "
                             "all output (for example the seller's own)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if not args.input_file:
        parser.error("give an input file, or --self-test")

    with open(args.input_file) as f:
        data = json.load(f)
    exclude = [u for u in args.exclude_usernames.split(",") if u]
    report, raw = run(data, per_keyword=args.per_keyword,
                      account_id=args.account_id, extra_exclude=exclude)
    out = args.out or "audience-report.md"
    rawp = args.raw or "audience-results.json"
    with open(out, "w") as f:
        f.write(report)
    with open(rawp, "w") as f:
        json.dump(raw, f, indent=2)
    print(f"Report: {out}")
    print(f"Raw results: {rawp}")
    print(f'Posts scanned: {raw["posts_scanned"]}  ·  '
          f'Buyer signals: {len(raw["buyer_signals"])}  ·  '
          f'Buyer spots: {len(raw["buyer_spots"])}  ·  '
          f'Seller spots: {len(raw["seller_spots"])}')
    return 0


def self_test():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "examples", "sample-input.json")) as f:
        sample = json.load(f)
    data = {"seller": sample["seller"], "keywords": sample["keywords"],
            "date": sample["date"]}
    report, raw = run(data, sample_posts=sample["sample_posts"], fetch=False)
    assert raw["posts_scanned"] == len(sample["sample_posts"]), raw["posts_scanned"]
    assert raw["buyer_signals"], "no buyer signals found in sample"
    assert any("gift" in " ".join(p["buyer_phrases"])
               for p in raw["buyer_signals"]), raw["buyer_signals"]
    assert any(a["username"] == "beads_by_rose" for a in raw["seller_spots"]), raw["seller_spots"]
    assert any(a["username"] == "gift_hunter_jane" for a in raw["buyer_spots"]), raw["buyer_spots"]
    # The seller's own handle in the sample input must be scrubbed.
    assert "sample_seller_beads" not in report
    assert "sample_seller_beads" not in json.dumps(raw)
    for section in ("Top buyer signals", "Gathering spots",
                    "Exact phrases buyers used", "Off Threads spots",
                    "First moves", "Honesty note"):
        assert section in report, section
    assert "—" not in report and "–" not in report
    print(report)
    print("SELF-TEST PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
