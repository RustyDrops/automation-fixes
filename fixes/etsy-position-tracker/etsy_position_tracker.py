#!/usr/bin/env python3
"""Etsy search position tracker.

Records where a shop's listings rank for its keywords, per locale
(US, UK, ...), and reports the gap between locales plus any drops
since the last check.

Why positions are recorded, not scraped: Etsy search results depend on
the viewer's locale, shipping destination, and sign-in state, and Etsy
blocks most automated scraping. The honest way to get a true position
is to run the search the way a buyer in that country sees it (signed
out, that country's locale, full pages of 60) and record what you find.
This tool takes those recorded checks, keeps the history, and does the
comparing nobody wants to do by hand.

Input file (JSON):
{
  "shop": "YourShop",
  "date": "2026-12-21",
  "checks": [
    {"keyword": "macrame rainbow", "locale": "US",
     "checked_depth": 180, "positions": [20, 163]},
    {"keyword": "macrame rainbow", "locale": "UK",
     "checked_depth": 120, "positions": [6, 11, 12]}
  ]
}
Positions are overall rank in the results (page 1 = 1-60, page 2 =
61-120, page 3 = 121-180). An empty positions list means: checked to
checked_depth, none of yours appeared.

Usage:
  python3 etsy_position_tracker.py check.json [--history history.json]
  python3 etsy_position_tracker.py --self-test
"""
import argparse
import json
import os
import sys

PAGE_SIZE = 60


def summarize(check):
    positions = sorted(check["positions"])
    return {
        "keyword": check["keyword"],
        "locale": check["locale"],
        "checked_depth": check["checked_depth"],
        "count": len(positions),
        "best": positions[0] if positions else None,
        "page1": sum(1 for p in positions if p <= PAGE_SIZE),
        "positions": positions,
    }


def locale_gaps(summaries):
    """Flag keywords where one locale is strong and another is weak."""
    gaps = []
    by_keyword = {}
    for s in summaries:
        by_keyword.setdefault(s["keyword"], []).append(s)
    for keyword, rows in by_keyword.items():
        if len(rows) < 2:
            continue
        strong = max(rows, key=lambda r: r["page1"])
        weak = min(rows, key=lambda r: r["page1"])
        if strong["page1"] >= 3 and weak["page1"] <= 1 and strong is not weak:
            gaps.append(
                f'"{keyword}": {strong["page1"]} of yours on page 1 in '
                f'{strong["locale"]} (best #{strong["best"]}), but only '
                f'{weak["page1"]} on page 1 in {weak["locale"]}'
                + (f' (best #{weak["best"]})' if weak["best"] else
                   f' (none in the top {weak["checked_depth"]})')
                + ". That pattern points at locale and shipping cost, "
                  "not keywords."
            )
    return gaps



def diff_against(previous, summaries):
    """Compare this run with the previous recorded run."""
    if not previous:
        return []
    prev = {(s["keyword"], s["locale"]): s for s in previous["summaries"]}
    lines = []
    for s in summaries:
        old = prev.get((s["keyword"], s["locale"]))
        if old is None:
            continue
        label = f'{s["locale"]} "{s["keyword"]}"'
        if old["best"] is not None and s["best"] is None:
            lines.append(f"DROP: {label} fell out of the top "
                         f'{s["checked_depth"]} (was best #{old["best"]}).')
        elif old["best"] is None and s["best"] is not None:
            lines.append(f"NEW: {label} appeared at #{s['best']} "
                         f'(was absent from the top {old["checked_depth"]}).')
        elif old["best"] is not None and s["best"] is not None:
            move = old["best"] - s["best"]
            if move >= 5:
                lines.append(f"UP: {label} best #{old['best']} -> #{s['best']}.")
            elif move <= -5:
                lines.append(f"DOWN: {label} best #{old['best']} -> #{s['best']}.")
        if s["page1"] != old["page1"]:
            lines.append(f'Page 1 count for {label}: '
                         f'{old["page1"]} -> {s["page1"]}.')
    return lines


def report(run, previous):
    summaries = run["summaries"]
    lines = [f'Shop: {run["shop"]}   Checked: {run["date"]}', ""]
    for s in summaries:
        if s["count"]:
            lines.append(
                f'{s["locale"]}  "{s["keyword"]}": {s["count"]} of yours in '
                f'the top {s["checked_depth"]}, best #{s["best"]}, '
                f'{s["page1"]} on page 1. Positions: '
                + ", ".join(str(p) for p in s["positions"]))
        else:
            lines.append(
                f'{s["locale"]}  "{s["keyword"]}": NONE of yours in the '
                f'top {s["checked_depth"]}.')
    gaps = locale_gaps(summaries)
    if gaps:
        lines += ["", "Locale gap:"]
        lines += [f"  - {g}" for g in gaps]
    changes = diff_against(previous, summaries)
    if changes:
        lines += ["", f'Changes since {previous["date"]}:']
        lines += [f"  - {c}" for c in changes]
    elif previous:
        lines += ["", f'No meaningful movement since {previous["date"]}.']
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("check_file", nargs="?", help="JSON file of recorded checks")
    parser.add_argument("--history", default="history.json",
                        help="history file to append this run to")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if not args.check_file:
        parser.error("give a check file, or --self-test")

    with open(args.check_file) as f:
        data = json.load(f)
    run = {"shop": data["shop"], "date": data["date"],
           "summaries": [summarize(c) for c in data["checks"]]}

    history = []
    if os.path.exists(args.history):
        with open(args.history) as f:
            history = json.load(f)
    previous = history[-1] if history else None

    print(report(run, previous))

    if not previous or previous["date"] != run["date"] or \
            previous["summaries"] != run["summaries"]:
        history.append(run)
        with open(args.history, "w") as f:
            json.dump(history, f, indent=2)
        print(f"\nSaved to {args.history} ({len(history)} run(s) on record).")
    return 0


def self_test():
    # Real recorded run, 2026-12-21, shop name removed.
    run1 = {"shop": "ExampleShop", "date": "2026-12-21", "summaries": [
        summarize({"keyword": "macrame rainbow", "locale": "US",
                   "checked_depth": 180, "positions": [20, 163]}),
        summarize({"keyword": "rainbow cake topper", "locale": "US",
                   "checked_depth": 180, "positions": []}),
        summarize({"keyword": "macrame rainbow", "locale": "UK",
                   "checked_depth": 120,
                   "positions": [6, 11, 12, 15, 21, 22, 26, 32, 49, 51,
                                 84, 97, 102]}),
    ]}
    uk = run1["summaries"][2]
    assert uk["page1"] == 10 and uk["best"] == 6 and uk["count"] == 13, uk
    gaps = locale_gaps(run1["summaries"])
    assert len(gaps) == 1 and "UK" in gaps[0] and "US" in gaps[0], gaps

    # A later run where US improves after a shipping change, UK slips.
    run2 = {"shop": "ExampleShop", "date": "2026-12-28", "summaries": [
        summarize({"keyword": "macrame rainbow", "locale": "US",
                   "checked_depth": 180, "positions": [9, 44, 71]}),
        summarize({"keyword": "rainbow cake topper", "locale": "US",
                   "checked_depth": 180, "positions": [58]}),
        summarize({"keyword": "macrame rainbow", "locale": "UK",
                   "checked_depth": 120, "positions": [14, 30, 55]}),
    ]}
    changes = diff_against(run1, run2["summaries"])
    joined = "\n".join(changes)
    assert "UP:" in joined and "NEW:" in joined, joined
    assert "Page 1 count" in joined, joined
    print(report(run1, None))
    print("\n--- second run ---\n")
    print(report(run2, run1))
    print("\nSELF-TEST PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
