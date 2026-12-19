"""Prospective test of the 28 Oct 2026 meeting from the collector's order books (PREREG Amendment 2, P2/P3).

Modes:
  quality  coverage of the books for the meeting's buckets: counts only, no prices or margins
  dryrun   run the P2 code on another meeting's books and print only invariant checks, never margins
  final    P2 (and P3 once the P1 fills exist) for the registered meeting; refuses to run before the statement
Run from this folder: uv run --no-project --with pandas --with numpy python3 prospective.py quality
Books are read from research/collector/data (pull them with the rsync line in research/collector/README.md).
"""
import argparse
import datetime as dt
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from fees import kalshi_fee

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
COLL = HERE.parents[1] / "collector"
DATA = COLL / "data"
EPS = 1e-12
THETA = .01
# Registered buckets that are single legs on both venues; the registered hike bucket (25+) spans two markets.
BUCKETS = {"hold": "hold", "cut25": "cut25", "cut50": "cut50p"}
MEETINGS = {"2026-10-28": {"statement": "2026-10-28T18:00:00Z"}, "2026-12-09": {"statement": "2026-12-09T19:00:00Z"}}
FEE_CASES = [(c, pm) for c in (100, 1) for pm in (0, 1)]


def utc(s):
    return pd.Timestamp(s).timestamp()


# ----------------------------------------------------------------------------- books
def claim_keys(meeting):
    c = pd.read_csv(COLL / "matched_claims.csv", dtype=str)
    c = c[c.claim_id.str.startswith(f"FED|{meeting}|") & c.outcome.isin(BUCKETS) & c.venue.isin(["kalshi", "polymarket"])]
    return {(r.venue, r.book_keys): BUCKETS[r.outcome] for r in c.itertuples()}


def kalshi_levels(book):
    """YES bids and YES asks (from NO bids) as (price, contracts), best first."""
    ob = book.get("orderbook_fp") or {}
    bids = sorted(((float(p), float(q)) for p, q in ob.get("yes_dollars") or []), key=lambda x: -x[0])
    asks = sorted(((round(1 - float(p), 10), float(q)) for p, q in ob.get("no_dollars") or []), key=lambda x: x[0])
    return bids, asks


def pm_levels(book):
    bids = sorted(((float(x["price"]), float(x["size"])) for x in book.get("bids") or []), key=lambda x: -x[0])
    asks = sorted(((float(x["price"]), float(x["size"])) for x in book.get("asks") or []), key=lambda x: x[0])
    return bids, asks


def load_books(meeting, start, end):
    keys = claim_keys(meeting)
    rows = []
    for venue, parse in (("kalshi", kalshi_levels), ("polymarket", pm_levels)):
        for f in sorted(DATA.glob(f"date=*/venue={venue}/{venue}-*.jsonl.gz")):
            hour = dt.datetime.strptime(f.name.split("-")[1][:11], "%Y%m%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()
            if hour + 3600 <= start or hour >= end:
                continue
            with gzip.open(f, "rt") as fh:
                for line in fh:
                    r = json.loads(line)
                    b = keys.get((venue, r.get("key")))
                    if b is None:
                        continue
                    cyc = r["cyc"] / 1000
                    if not start <= cyc < end:
                        continue
                    row = dict(cyc=cyc, venue=venue, bucket=b, t_req=r.get("t_req"), t_resp=r.get("t_resp"),
                               venue_ts=r.get("venue_ts"), cad=r.get("cad"), error=r.get("error"), bids=[], asks=[])
                    if r.get("book") is not None:
                        row["bids"], row["asks"] = parse(r["book"])
                    rows.append(row)
    d = pd.DataFrame(rows)
    if len(d):
        d = d.sort_values(["venue", "bucket", "cyc", "t_resp"]).drop_duplicates(["venue", "bucket", "cyc"], keep="last")
    return d


def valid(bids, asks):
    return bool(bids) and bool(asks) and 0 < bids[0][0] < asks[0][0] < 1


def pair(d):
    k = d[d.venue == "kalshi"].set_index(["bucket", "cyc"])
    p = d[d.venue == "polymarket"].set_index(["bucket", "cyc"])
    j = k.join(p, lsuffix="_k", rsuffix="_p", how="outer").reset_index()
    for v in ("k", "p"):
        j[f"valid_{v}"] = [isinstance(b, list) and isinstance(a, list) and valid(b, a) for b, a in zip(j[f"bids_{v}"], j[f"asks_{v}"])]
    return j


# ----------------------------------------------------------------------------- margins
def pm_fee(p, on):
    return .05 * p * (1 - p) * on


def legs(row, direction):
    """Levels of the two legs, best first. A: buy PM YES at its asks, buy Kalshi NO at 1 - Kalshi YES bids.
    B: buy Kalshi YES at its asks, buy PM NO at 1 - PM YES bids. Returns (pm_levels, kalshi_levels, sign) where the
    gross margin per contract is sign * (kalshi_price - pm_price) in YES terms."""
    if direction == "A":
        return row.asks_p, row.bids_k, 1
    return row.bids_p, row.asks_k, -1


def top_margin(row, direction, c, pm_on, R):
    pm, k, s = legs(row, direction)
    p, q = pm[0][0], k[0][0]
    g = s * (q - p)
    kleg = 1 - q if direction == "A" else q                       # price of the Kalshi contract bought
    net = g - pm_fee(p, pm_on) - kalshi_fee(kleg, c) - R * (1 - g)
    return g, float(net), min(pm[0][1], k[0][1])


def depth(row, direction, pm_on, R, theta=THETA, cap=2_000_000):
    """Largest integer Q whose average net margin over the first Q contracts exceeds theta, walking both books level
    by level; the Kalshi fee is charged per Kalshi price level on the quantity taken there. 0 if no Q qualifies."""
    pm, k, s = legs(row, direction)
    i = j = 0
    used_pm = used_k = 0.0
    q_done, gross_sum, pmfee_sum, cap_sum, kfee_prev = 0.0, 0.0, 0.0, 0.0, 0.0
    best = 0
    while i < len(pm) and j < len(k) and q_done < cap:
        p, ps = pm[i]
        kp, ks = k[j]
        x = min(ps - used_pm, ks - used_k)
        g = s * (kp - p)
        kleg = 1 - kp if direction == "A" else kp
        qs = np.arange(np.floor(q_done) + 1, np.floor(q_done + x + EPS) + 1)  # integer Q inside this chunk
        if len(qs):
            dq = qs - q_done
            num = (gross_sum + g * dq - pmfee_sum - pm_fee(p, pm_on) * dq - R * (cap_sum + (1 - g) * dq)
                   - kfee_prev - np.ceil(7 * (used_k + dq) * kleg * (1 - kleg) - EPS) / 100)
            ok = np.nonzero(num / qs > theta + EPS)[0]
            if len(ok):
                best = int(qs[ok[-1]])
        gross_sum += g * x
        pmfee_sum += pm_fee(p, pm_on) * x
        cap_sum += (1 - g) * x
        used_pm += x
        used_k += x
        q_done += x
        if used_k >= ks - EPS:                                      # Kalshi level exhausted: its fee is final
            kfee_prev += np.ceil(7 * ks * kleg * (1 - kleg) - EPS) / 100
            j, used_k = j + 1, 0.0
        if used_pm >= ps - EPS:
            i, used_pm = i + 1, 0.0
    return best


def runs(df):
    """Runs of consecutive snapshots with flag True per bucket and direction. df holds every valid paired snapshot with
    its cadence in seconds; a snapshot that is missing, invalid or unflagged ends a run."""
    out = []
    for (b, dirn), g in df.sort_values("cyc").groupby(["bucket", "direction"]):
        start = last = None
        for t, f, cad in zip(g.cyc, g.flag, g.cad):
            if start is not None and (not f or abs(t - last - last_cad) > 1):
                out.append(dict(bucket=b, direction=dirn, start=start, end=last, minutes=(last - start + last_cad) / 60))
                start = None
            if f:
                start = t if start is None else start
                last, last_cad = t, cad
        if start is not None:
            out.append(dict(bucket=b, direction=dirn, start=start, end=last, minutes=(last - start + last_cad) / 60))
    return pd.DataFrame(out, columns=["bucket", "direction", "start", "end", "minutes"])


def cadence_for(meeting):
    st = utc(MEETINGS[meeting]["statement"])
    return lambda t: 30 if st - 7200 <= t < st + 4 * 3600 else 60


def p2(j, R_of_t, fee_cases=FEE_CASES):
    both = j[j.valid_k & j.valid_p]
    rows = []
    for r in both.itertuples():
        R = R_of_t(r.cyc)
        for dirn in ("A", "B"):
            for c, pm_on in fee_cases:
                g, net, top_q = top_margin(r, dirn, c, pm_on, R)
                rows.append(dict(cyc=r.cyc, bucket=r.bucket, direction=dirn, C=c, pm_fee=pm_on, gross=g, net=net, top_qty=top_q,
                                 depth=depth(r, dirn, pm_on, R) if (c == 100 and net > THETA + EPS) else 0))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- modes
def coverage(j):
    g = j.groupby("bucket")
    return pd.DataFrame({"ticks": g.size(), "kalshi_rec": g.bids_k.apply(lambda s: s.notna().sum()),
                         "pm_rec": g.bids_p.apply(lambda s: s.notna().sum()), "kalshi_valid": g.valid_k.sum(),
                         "pm_valid": g.valid_p.sum(), "both_valid": g.apply(lambda x: int((x.valid_k & x.valid_p).sum()))})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["quality", "dryrun", "final"])
    ap.add_argument("--meeting", default="2026-10-28")
    a = ap.parse_args()
    meeting = a.meeting if a.mode != "dryrun" or a.meeting != "2026-10-28" else "2026-12-09"
    st = utc(MEETINGS[meeting]["statement"])
    start, end = (st - 7 * 86400, st) if a.mode != "dryrun" else (utc("2026-10-21T00:00:00Z"), time.time())
    j = pair(load_books(meeting, start, end))
    if a.mode == "quality":
        print(f"{meeting} books {pd.Timestamp(start, unit='s')} -> {pd.Timestamp(min(end, time.time()), unit='s')} UTC")
        print(coverage(j).to_string())
        return 0
    if a.mode == "dryrun":
        res = p2(j, lambda t: 0.0)
        tops = res[(res.C == 100) & (res.pm_fee == 0)].pivot_table(index=["cyc", "bucket"], columns="direction", values="gross")
        checks = {
            "paired valid snapshots": int((j.valid_k & j.valid_p).sum()),
            "gross_A + gross_B < 0 on every snapshot (two spreads)": bool((tops.A + tops.B < 0).all()),
            "net <= gross in every fee case": bool((res.net <= res.gross + EPS).all()),
            "depth >= 0 and 0 whenever top net <= 1c": bool((res.depth >= 0).all() and (res[res.net <= THETA + EPS].depth == 0).all()),
            "C=1 net <= C=100 net + 1c": bool((res[res.C == 1].net.values <= res[res.C == 100].net.values + .01 + EPS).all()),
        }
        for k, v in checks.items():
            print(f"{k}: {v}")
        return 0 if all(v for k, v in checks.items() if isinstance(v, bool)) else 1
    if time.time() < st:
        print("final mode runs only after the statement", file=sys.stderr)
        return 2
    raise SystemExit("final mode: carry inputs (EFFR to the settlement proxy) and P3 join are added after the decision")


if __name__ == "__main__":
    sys.exit(main())
