"""Checks for prospective.py on synthetic books (Amendment 2 definitions).
Run from this folder: uv run --no-project --with pandas --with numpy --with pytest python3 -m pytest -q test_prospective.py
"""
import random
from types import SimpleNamespace

import pandas as pd
import pytest

import prospective as P


def test_side_aggregates_drops_zero_and_rejects_bad_levels():
    agg = P.side([["0.60", "5"], ["0.60", "7"], ["0.59", "0"]])
    assert agg == {P.Decimal("0.60"): P.Decimal("12")}
    with pytest.raises(P.BadBook):
        P.side([["1.2", "3"]])
    with pytest.raises(P.BadBook):
        P.side([["0.5", "-1"]])
    with pytest.raises(P.BadBook):
        P.side([["nan", "1"]])


def test_kalshi_no_bids_become_yes_asks_and_classification():
    bids, asks = P.kalshi_book({"orderbook_fp": {"yes_dollars": [["0.59", "5"], ["0.60", "100"]], "no_dollars": [["0.38", "50"], ["0.37", "9"]]}})
    assert bids[0] == (0.60, 100.0) and asks[0] == pytest.approx((0.62, 50.0)) and asks[1] == pytest.approx((0.63, 9.0))
    assert P.classify(bids, asks) == "valid"
    assert P.classify([], asks) == "one_sided" and P.classify([], []) == "empty"
    assert P.classify([(0.6, 1)], [(0.6, 1)]) == "locked" and P.classify([(0.61, 1)], [(0.6, 1)]) == "crossed"


B = SimpleNamespace(bids_k=[(0.60, 100)], asks_k=[(0.62, 50)], bids_p=[(0.55, 10)], asks_p=[(0.57, 200)])


def test_directions_and_spread_identity():
    ka, pa = P.purchase_legs(B, "A")
    kb, pb = P.purchase_legs(B, "B")
    ga = P.top_margins(ka, pa, 0, 0.0)["gross"]
    gb = P.top_margins(kb, pb, 0, 0.0)["gross"]
    assert ga == pytest.approx(0.60 - 0.57) and gb == pytest.approx(0.55 - 0.62)
    assert ga + gb == pytest.approx(-(0.02 + 0.02))


def test_top_net_and_na_without_carry():
    k, pm = P.purchase_legs(B, "A")                              # Kalshi NO at 0.40, PM YES at 0.57
    t = P.top_margins(k, pm, 0.05, 0.001)
    assert t["net_c100"] == pytest.approx(0.03 - 1.68 / 100 - 0.05 * 0.57 * 0.43 - 0.001 * 0.97)
    assert t["net_c1"] == pytest.approx(0.03 - 0.02 - 0.05 * 0.57 * 0.43 - 0.001 * 0.97)
    assert pd.isna(P.top_margins(k, pm, 0, None)["net_c100"])
    assert P.depth(k, pm, 0, None) is None


def test_depth_hand_case():
    k, pm = P.purchase_legs(B, "A")
    # M(Q) = 1 - (0.97 Q + ceil(1.68 Q)/100)/Q: Q = 1, 2, 3 give exactly 1 cent (not above); Q = 100 gives 1.32 cents.
    assert P.depth(k, pm, 0, 0.0) == 100
    assert P.depth(k, pm, 0.05, 0.0) == 0


@pytest.mark.parametrize("seed", range(60))
def test_depth_matches_bruteforce(seed):
    rnd = random.Random(seed)
    def levels(base, step):
        out, p = [], base
        for _ in range(rnd.randint(1, 4)):
            out.append((round(p, 3), rnd.choice([0.5, 1, 3, 7.5, 20, 60, 150])))
            p += step * rnd.choice([0.001, 0.01, 0.02])
        return out
    pk = rnd.uniform(0.05, 0.9)
    k = levels(pk, 1)
    pm = levels(max(0.01, 1 - pk - rnd.uniform(-0.01, 0.06)), 1)
    alpha, R = rnd.choice([0, 0.05]), rnd.choice([0, 0.0005])
    assert P.depth(k, pm, alpha, R) == P.depth_bruteforce(k, pm, alpha, R)


def test_runs_adjacent_ticks_and_breaks():
    df = pd.DataFrame(dict(bucket="hold", direction="A", alpha=0.0, cyc=[0, 60, 120, 240, 300, 360], cad=60,
                           hit=[True, True, False, True, True, True]))
    r = P.runs(df, "hit")
    assert list(r.n) == [2, 3] and list(r.span_min) == [1.0, 2.0]
    gap = pd.DataFrame(dict(bucket="hold", direction="A", alpha=0.0, cyc=[0, 60, 180], cad=60, hit=[True] * 3))
    assert list(P.runs(gap, "hit").n) == [2, 1]
    fast = pd.DataFrame(dict(bucket="hold", direction="A", alpha=0.0, cyc=[0, 30, 60], cad=30, hit=[True] * 3))
    assert list(P.runs(fast, "hit").n) == [3]


def test_pairing_envelope_and_lag():
    base = dict(bucket="hold", cyc=1000.0, path="x", line=1, bids=[(0.5, 1)], asks=[(0.52, 1)], state="valid", min_order=None, tick=None)
    d = pd.DataFrame([dict(base, venue="kalshi", t_req=1000_100, t_resp=1000_400, venue_ts=None),
                      dict(base, venue="polymarket", t_req=1000_200, t_resp=1000_600, venue_ts=1000_590)])
    j = P.pair(d, "2026-10-28", T=1e12)
    assert j.reason.iloc[0] == "valid"
    d2 = d.copy()
    d2.loc[1, "t_resp"] = 1006_500                                 # envelope 6.4 s
    assert P.pair(d2, "2026-10-28", T=1e12).reason.iloc[0] == "envelope"
    d3 = d.copy()
    d3.loc[1, "venue_ts"] = 900_000                                # PM lag 100.6 s
    assert P.pair(d3, "2026-10-28", T=1e12).reason.iloc[0] == "pm_lag"
    assert P.pair(d3, "2026-10-28", T=1e12, lag_screen=False).reason.iloc[0] == "valid"
