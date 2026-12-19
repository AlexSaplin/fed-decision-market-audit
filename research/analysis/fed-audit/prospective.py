"""Prospective test of the 28 Oct 2026 meeting from the collector's order books: PREREG Amendment 2, P2 and P3.

Modes:
  quality  availability of the books per bucket and exclusion reason: counts only, no prices or margins
  dryrun   run the P2 code on another meeting's books and print only invariant checks, never margins
  final    P2 and P3 for the registered meeting; refuses to run before the statement
Run from this folder: uv run --no-project --with pandas --with numpy python3 prospective.py quality
Books are read from research/collector/data (pull them with the rsync line in research/collector/README.md).
Carry needs build_prospective/settlement.json ({bucket: settlement-proxy unix seconds}) and an EFFR series
(day_ts, rate in percent) covering the window; without them net margins are NA, never zero-carry.
"""
import argparse
import datetime as dt
import gzip
import json
import math
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
OUT = HERE / "build_prospective"
COLL = HERE.parents[1] / "collector"
DATA = COLL / "data"
EPS = 1e-12
THETA = .01
ALPHAS = (0.0, 0.05)                      # Polymarket fee coefficient
CS = (1, 100)                             # Kalshi order sizes for top-price margins
ENVELOPE_S, ENVELOPE_SENS = 5, (1, 15)
PM_LAG = (-1, 60)
# Collector outcome -> analysis bucket. P1 (replication) uses the first three; P2 uses all five.
BUCKETS = {"hold": "hold", "cut25": "cut25", "cut50": "cut50p", "hike25": "hike25", "hike50": "hike50p"}
P1_BUCKETS = ("hold", "cut25", "cut50p")
MEETINGS = {"2026-10-28": {"statement": "2026-10-28T18:00:00Z", "fast_from": "2026-10-28T16:00:00Z"},
            "2026-12-09": {"statement": "2026-12-09T19:00:00Z", "fast_from": "2026-12-09T17:00:00Z"}}


def utc(s):
    return pd.Timestamp(s).timestamp()


def kalshi_fee(q, p):
    """Stipulated Kalshi fee in dollars for q contracts at price p (Amendment 2)."""
    return math.ceil(100 * (0.07 * q * p * (1 - p)) - EPS) / 100


# ----------------------------------------------------------------------------- book parsing
class BadBook(ValueError):
    pass


def side(levels, price_key=None, size_key=None):
    """Aggregate one side: native decimals, zero sizes dropped, equal prices summed. Returns {Decimal price: Decimal qty}."""
    agg = {}
    for lv in levels or []:
        try:
            p, q = (Decimal(str(lv[price_key])), Decimal(str(lv[size_key]))) if price_key else (Decimal(str(lv[0])), Decimal(str(lv[1])))
        except (InvalidOperation, KeyError, IndexError, TypeError):
            raise BadBook("malformed level")
        if not (p.is_finite() and q.is_finite()) or q < 0:
            raise BadBook("non-finite or negative")
        if q == 0:
            continue
        if not 0 < p < 1:
            raise BadBook("price outside (0,1)")
        agg[p] = agg.get(p, Decimal(0)) + q
    return agg


def kalshi_book(book):
    """YES bids (best first) and YES asks implied by NO bids (best first), as (price, qty) floats."""
    ob = book.get("orderbook_fp")
    if ob is None:
        raise BadBook("no orderbook_fp")
    yes, no = side(ob.get("yes_dollars")), side(ob.get("no_dollars"))
    bids = sorted(((float(p), float(q)) for p, q in yes.items()), key=lambda x: -x[0])
    asks = sorted(((float(1 - p), float(q)) for p, q in no.items()), key=lambda x: x[0])
    return bids, asks


def pm_book(book):
    bids = sorted(((float(p), float(q)) for p, q in side(book.get("bids"), "price", "size").items()), key=lambda x: -x[0])
    asks = sorted(((float(p), float(q)) for p, q in side(book.get("asks"), "price", "size").items()), key=lambda x: x[0])
    return bids, asks


def classify(bids, asks):
    if not bids and not asks:
        return "empty"
    if not bids or not asks:
        return "one_sided"
    b, a = bids[0][0], asks[0][0]
    if b == a:
        return "locked"
    if b > a:
        return "crossed"
    return "valid" if 0 < b < a < 1 else "invalid"


# ----------------------------------------------------------------------------- loading and pairing
def claim_keys(meeting):
    c = pd.read_csv(COLL / "matched_claims.csv", dtype=str)
    c = c[c.claim_id.str.startswith(f"FED|{meeting}|") & c.outcome.isin(BUCKETS) & c.venue.isin(["kalshi", "polymarket"])]
    return {(r.venue, r.book_keys): BUCKETS[r.outcome] for r in c.itertuples()}


def scheduled_cadence(meeting, cyc):
    return 30 if cyc >= utc(MEETINGS[meeting]["fast_from"]) else 60


def load_records(meeting, start, end):
    keys = claim_keys(meeting)
    rows = []
    for venue, parse in (("kalshi", kalshi_book), ("polymarket", pm_book)):
        for f in sorted(DATA.glob(f"date=*/venue={venue}/{venue}-*.jsonl.gz")):
            hour = dt.datetime.strptime(f.name.split("-")[1][:11], "%Y%m%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()
            if hour + 3600 <= start or hour >= end:
                continue
            with gzip.open(f, "rt") as fh:
                for line_no, line in enumerate(fh, 1):
                    r = json.loads(line)
                    b = keys.get((venue, r.get("key")))
                    if b is None or not start <= r["cyc"] / 1000 < end:
                        continue
                    row = dict(venue=venue, bucket=b, cyc=r["cyc"] / 1000, t_req=r.get("t_req"), t_resp=r.get("t_resp"),
                               venue_ts=r.get("venue_ts"), path=str(f), line=line_no, raw=line.strip(), bids=None, asks=None,
                               state="missing_book" if r.get("book") is None else None,
                               min_order=(r.get("book") or {}).get("min_order_size"), tick=(r.get("book") or {}).get("tick_size"))
                    if row["state"] is None:
                        try:
                            row["bids"], row["asks"] = parse(r["book"])
                            row["state"] = classify(row["bids"], row["asks"])
                        except BadBook:
                            row["state"] = "malformed"
                    rows.append(row)
    d = pd.DataFrame(rows)
    if not len(d):
        return d
    d = d.drop_duplicates("raw")                                   # identical duplicate records collapse
    d = d.sort_values(["venue", "bucket", "cyc", "t_resp", "t_req", "path", "line"])
    return d.drop_duplicates(["venue", "bucket", "cyc"], keep="first").drop(columns="raw")


def pair(d, meeting, T, envelope=ENVELOPE_S, lag_screen=True):
    """One row per scheduled bucket-tick with both venues' records and an exclusion reason (or 'valid')."""
    k = d[d.venue == "kalshi"].set_index(["bucket", "cyc"]).add_suffix("_k")
    p = d[d.venue == "polymarket"].set_index(["bucket", "cyc"]).add_suffix("_p")
    j = k.join(p, how="outer").reset_index()
    j["cad"] = [scheduled_cadence(meeting, c) for c in j.cyc]
    reason = []
    for r in j.itertuples():
        if not isinstance(r.state_k, str) or not isinstance(r.state_p, str):
            reason.append("missing_record")
            continue
        if r.state_k != "valid" or r.state_p != "valid":
            reason.append(f"kalshi_{r.state_k}" if r.state_k != "valid" else f"polymarket_{r.state_p}")
            continue
        tq = [r.t_req_k / 1000, r.t_req_p / 1000]
        ts = [r.t_resp_k / 1000, r.t_resp_p / 1000]
        if min(tq) < r.cyc or max(ts) >= min(r.cyc + r.cad, T):
            reason.append("outside_interval")
        elif max(ts) - min(tq) > envelope:
            reason.append("envelope")
        elif lag_screen and (r.venue_ts_p is None or not PM_LAG[0] <= (r.t_resp_p - r.venue_ts_p) / 1000 <= PM_LAG[1]):
            reason.append("pm_lag")
        else:
            reason.append("valid")
    j["reason"] = reason
    return j


# ----------------------------------------------------------------------------- margins
def purchase_legs(r, direction):
    """Purchase levels (price, qty), cheapest first. A: Kalshi NO at 1 - YES bids, PM YES at asks.
    B: Kalshi YES at asks, PM NO at 1 - PM YES bids. Quantities are unchanged by complementing."""
    if direction == "A":
        return [(1 - p, q) for p, q in r.bids_k], list(r.asks_p)
    return list(r.asks_k), [(1 - p, q) for p, q in r.bids_p]


def top_margins(k, pm, alpha, R):
    pk, pp = k[0][0], pm[0][0]
    gross = 1 - pk - pp
    out = {"gross": gross, "top_qty_k": k[0][1], "top_qty_p": pm[0][1], "top_qty_min": min(k[0][1], pm[0][1])}
    for c in CS:
        out[f"net_c{c}"] = (gross - kalshi_fee(c, pk) / c - alpha * pp * (1 - pp) - R * (pk + pp)) if R is not None else np.nan
    return out


def depth(k, pm, alpha, R, theta=THETA):
    """Largest integer Q with M(Q) > theta (M of Amendment 2), searching every integer total within recorded depth.
    Kalshi fees are rounded once per distinct consumed price, partial levels included. Returns 0 if none qualifies."""
    if R is None:
        return None
    i = j = 0
    used_k = used_p = 0.0
    q0 = lk = lp = fk_done = pf = 0.0
    best = 0
    while i < len(k) and j < len(pm):
        pk, qk = k[i]
        pp, qp = pm[j]
        x = min(qk - used_k, qp - used_p)
        s = 1 - pk - pp - alpha * pp * (1 - pp) - R * (pk + pp)        # per-contract numerator before the Kalshi fee
        a = q0 - lk - lp - fk_done - alpha * pf - R * (lk + lp) - theta * q0
        m = s - theta
        c = 7 * pk * (1 - pk)                                       # unrounded Kalshi fee, cents per contract
        n0 = used_k
        lo, hi = math.floor(q0) + 1, math.floor(q0 + x + EPS)       # integer totals inside this chunk

        def h(Q):
            dq = Q - q0
            return a + m * dq - np.ceil(c * (n0 + dq) - EPS) / 100

        if hi >= lo:
            slope = m - c / 100                                     # slope of the upper bound u(dq) = a - c n0/100 + slope dq
            u0 = a - c * n0 / 100
            if slope >= 0:
                cand = np.arange(max(lo, hi - int(min(hi - lo, 0.01 / max(slope, 1e-15)) + 2)), hi + 1, dtype=float)
            else:
                d_u = u0 / (-slope)                                 # u > 0 only for dq < d_u
                d_l = (u0 - 0.01) / (-slope)                        # u > 0.01, hence h > 0, for dq < d_l
                if math.floor(q0 + d_l) - 1 >= hi:                  # the whole chunk is inside the sure region
                    cand = np.array([float(hi)])
                else:
                    q_hi = min(hi, math.floor(q0 + d_u + 1))
                    q_lo = max(lo, math.floor(q0 + d_l) - 1)
                    cand = np.arange(q_lo, q_hi + 1, dtype=float) if q_hi >= q_lo else np.array([])
                    if q_lo - 1 >= lo and h(q_lo - 1) > EPS:
                        best = max(best, q_lo - 1)
            if len(cand):
                ok = cand[h(cand) > EPS]
                if len(ok):
                    best = max(best, int(ok.max()))
        lk += pk * x
        lp += pp * x
        pf += pp * (1 - pp) * x
        used_k += x
        used_p += x
        q0 += x
        if used_k >= qk - EPS:
            fk_done += kalshi_fee(qk, pk)
            i, used_k = i + 1, 0.0
        if used_p >= qp - EPS:
            j, used_p = j + 1, 0.0
    return best


def depth_bruteforce(k, pm, alpha, R, theta=THETA):
    """Reference implementation for tests: evaluate M(Q) at every integer Q."""
    total = int(math.floor(min(sum(q for _, q in k), sum(q for _, q in pm)) + EPS))
    best = 0
    for Q in range(1, total + 1):
        cost, fee_k, fee_p = 0.0, 0.0, 0.0
        for levels, is_k in ((k, True), (pm, False)):
            left = Q
            for p, q in levels:
                take = min(q, left)
                if take <= 0:
                    break
                cost += p * take
                fee_k += kalshi_fee(take, p) if is_k else 0
                fee_p += 0 if is_k else alpha * take * p * (1 - p)
                left -= take
        if (Q - cost - fee_k - fee_p - R * cost) / Q > theta + EPS:
            best = Q
    return best


def margins(j, R_of, walk=True):
    rows = []
    for r in j[j.reason == "valid"].itertuples():
        R = R_of(r.bucket, max(r.t_resp_k, r.t_resp_p) / 1000)
        for direction in ("A", "B"):
            k, pm = purchase_legs(r, direction)
            for alpha in ALPHAS:
                row = dict(cyc=r.cyc, bucket=r.bucket, cad=r.cad, direction=direction, alpha=alpha, R=R,
                           mid_k=(r.bids_k[0][0] + r.asks_k[0][0]) / 2, mid_p=(r.bids_p[0][0] + r.asks_p[0][0]) / 2,
                           spread_k=r.asks_k[0][0] - r.bids_k[0][0], spread_p=r.asks_p[0][0] - r.bids_p[0][0])
                row.update(top_margins(k, pm, alpha, R))
                row["depth"] = depth(k, pm, alpha, R) if walk else None
                rows.append(row)
    return pd.DataFrame(rows)


def runs(df, flag, keys=("bucket", "direction", "alpha"), cad_of=None):
    """Maximal sequences of flagged observations at adjacent scheduled ticks; df holds every valid observation."""
    out = []
    for key, g in df.sort_values("cyc").groupby(list(keys)):
        start = last = None
        n = 0
        for t, f, cad in zip(g.cyc, g[flag], g.cad):
            if start is not None and (not f or abs(t - last - last_cad) > 1):
                out.append(dict(zip(keys, key), start=start, end=last, n=n, span_min=(last - start) / 60))
                start = None
            if f:
                if start is None:
                    start, n = t, 0
                last, last_cad, n = t, cad, n + 1
        if start is not None:
            out.append(dict(zip(keys, key), start=start, end=last, n=n, span_min=(last - start) / 60))
    return pd.DataFrame(out)


# ----------------------------------------------------------------------------- carry inputs
def carry_function():
    """R(bucket, t) from settlement.json and the EFFR series; None when an input is missing (net becomes NA)."""
    sp, ef = OUT / "settlement.json", OUT / "effr_daily.csv"
    if not sp.exists() or not ef.exists():
        return lambda b, t: None
    S = json.loads(sp.read_text())
    e = pd.read_csv(ef).sort_values("day_ts")
    days, rate = e.day_ts.to_numpy(float), e.rate.to_numpy(float) / 100

    def R(b, t):
        s = S.get(b)
        if s is None or s < t or t < days[0] or s > days[-1] + 86400:
            return None
        grid = np.arange(math.floor(t / 86400) * 86400, s, 86400)
        total = 0.0
        for d0 in grid:
            lo, hi = max(t, d0), min(s, d0 + 86400)
            idx = np.searchsorted(days, d0, side="right") - 1          # last published value at or before the day
            total += rate[idx] * (hi - lo) / (365 * 86400)
        return total
    return R


# ----------------------------------------------------------------------------- modes
def availability(j):
    return j.groupby(["bucket", "reason"]).size().unstack(fill_value=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["quality", "dryrun", "final"])
    a = ap.parse_args()
    meeting = "2026-12-09" if a.mode == "dryrun" else "2026-10-28"
    T = utc(MEETINGS[meeting]["statement"])
    if a.mode == "dryrun":
        start, end = utc("2026-10-21T00:00:00Z"), min(time.time(), T)
    else:
        start, end = T - 7 * 86400, T
    j = pair(load_records(meeting, start, end), meeting, T)
    if a.mode == "quality":
        print(f"{meeting}: scheduled bucket-ticks by exclusion reason, {pd.Timestamp(start, unit='s')} -> {pd.Timestamp(min(end, time.time()), unit='s')} UTC")
        print(availability(j).to_string())
        return 0
    if a.mode == "dryrun":
        m = margins(j, lambda b, t: 0.0)
        top = m[m.alpha == 0].pivot_table(index=["cyc", "bucket"], columns="direction", values="gross")
        sub = m.sample(min(len(m), 40), random_state=2) if len(m) else m
        checks = {
            "valid pairs": int((j.reason == "valid").sum()),
            "gross_A + gross_B = -(spread_K + spread_P)": bool(np.allclose(top.A + top.B, -(m[m.alpha == 0].groupby(["cyc", "bucket"]).first()[["spread_k", "spread_p"]].sum(axis=1)).values)),
            "net <= gross": bool((m.net_c100 <= m.gross + EPS).all() and (m.net_c1 <= m.gross + EPS).all()),
            "depth matches brute force on a sample": all(
                depth(*purchase_legs(r, r.direction), r.alpha, 0.0) == depth_bruteforce(*purchase_legs(r, r.direction), r.alpha, 0.0)
                for r in j[j.reason == "valid"].merge(sub[["cyc", "bucket", "direction", "alpha"]], on=["cyc", "bucket"]).itertuples()
                if sum(q for _, q in purchase_legs(r, r.direction)[0]) < 20000),
        }
        for k_, v in checks.items():
            print(f"{k_}: {v}")
        return 0 if all(v for v in checks.values() if isinstance(v, bool)) else 1
    if time.time() < T:
        print("final mode runs only after the statement", file=sys.stderr)
        return 2
    OUT.mkdir(exist_ok=True)
    freeze = json.loads((HERE / "PREREG.freeze_A2.json").read_text())
    F = utc(freeze["frozen_at_utc"])
    R_of = carry_function()
    results = {}
    for env in (ENVELOPE_S,) + ENVELOPE_SENS:
        for lag in (True, False):
            jj = pair(load_records(meeting, start, end), meeting, T, envelope=env, lag_screen=lag)
            jj.drop(columns=[c for c in jj.columns if c.startswith(("bids", "asks"))]).to_csv(OUT / f"pairs_env{env}_lag{int(lag)}.csv.gz", index=False)
            mm = margins(jj, R_of, walk=(env == ENVELOPE_S and lag))
            mm.to_csv(OUT / f"margins_env{env}_lag{int(lag)}.csv.gz", index=False)
            results[(env, lag)] = mm
    m = results[(ENVELOPE_S, True)]
    for name, lo in (("primary", max(F, utc("2026-10-22T00:00:00Z"))), ("from_22oct", utc("2026-10-22T00:00:00Z")), ("full_week", T - 7 * 86400)):
        w = m[m.cyc >= lo]
        w.assign(window=name).to_csv(OUT / f"margins_{name}.csv.gz", index=False)
    for flag in ("net_c100", "net_c1"):
        mm = m.assign(pos=m[flag] > 0, hit=m[flag] > THETA + EPS)
        runs(mm, "pos").to_csv(OUT / f"runs_{flag}_positive.csv", index=False)
        runs(mm, "hit").to_csv(OUT / f"runs_{flag}_above1c.csv", index=False)
    print("final outputs written to", OUT, "- summary tables are built by the reporting step")
    return 0


if __name__ == "__main__":
    sys.exit(main())
