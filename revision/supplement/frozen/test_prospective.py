"""Hand-computed checks for prospective.py on synthetic books.
Run from this folder: uv run --no-project --with pandas --with numpy --with pytest python3 -m pytest -q test_prospective.py
"""
from types import SimpleNamespace

import pandas as pd
import pytest

import prospective as P


def book(kb, ka, pb, pa):
    return SimpleNamespace(bids_k=kb, asks_k=ka, bids_p=pb, asks_p=pa)


# Kalshi YES 0.60 bid x100, YES ask 0.62 x50 (NO bid 0.38); Polymarket YES 0.55 bid x10, 0.57 ask x200.
B = book([(0.60, 100)], [(0.62, 50)], [(0.55, 10)], [(0.57, 200)])


def test_kalshi_levels_convert_no_bids_to_yes_asks():
    bids, asks = P.kalshi_levels({"orderbook_fp": {"yes_dollars": [["0.59", "5"], ["0.60", "100"]], "no_dollars": [["0.38", "50"], ["0.37", "9"]]}})
    assert bids[0] == (0.60, 100.0) and asks[0] == (0.62, 50.0) and asks[1] == (0.63, 9.0)


def test_gross_directions_sum_to_minus_two_spreads():
    ga, _, _ = P.top_margin(B, "A", 100, 0, 0.0)
    gb, _, _ = P.top_margin(B, "B", 100, 0, 0.0)
    assert ga == pytest.approx(0.03) and gb == pytest.approx(-0.07) and ga + gb == pytest.approx(-0.04)


def test_top_net_fees_and_carry():
    # Kalshi leg buys NO at 0.40: fee ceil(7*100*0.24)=168 cents per 100 -> 0.0168; PM fee 0.05*0.57*0.43; carry R(1-g)
    _, net, q = P.top_margin(B, "A", 100, 1, 0.001)
    assert net == pytest.approx(0.03 - 0.0168 - 0.05 * 0.57 * 0.43 - 0.001 * 0.97)
    assert q == 100
    _, net1, _ = P.top_margin(B, "A", 1, 0, 0.0)
    assert net1 == pytest.approx(0.03 - 0.02)


def test_depth_largest_q_with_average_above_theta():
    # avg(Q) = 0.03 - ceil(1.68 Q)/100/Q: Q=1 -> 0.01 (not above), Q=2 -> 0.03-0.04/2=0.01, Q=3 -> 0.03-0.06/3=0.01,
    # Q=5 -> 0.03 - 0.09/5 = 0.012 > 0.01; the average tends to 0.0132, so every Q up to the Kalshi depth of 100 qualifies.
    assert P.depth(B, "A", 0, 0.0) == 100
    # with the PM fee (0.012255 per share) the average never exceeds one cent
    assert P.depth(B, "A", 1, 0.0) == 0


def test_depth_stops_where_a_worse_level_pulls_the_average_down():
    b = book([(0.60, 10), (0.58, 1000)], [(0.62, 5)], [(0.55, 1)], [(0.57, 2000)])
    # first 10 contracts gross 3c, then 1c gross; average falls below 1c net once enough 1c contracts are added
    q = P.depth(b, "A", 0, 0.0)
    assert 10 <= q < 1010
    avg = lambda Q: (0.03 * 10 + 0.01 * (Q - 10) - 0.17 - P.np.ceil(7 * (Q - 10) * 0.42 * 0.58 - 1e-12) / 100) / Q
    assert avg(q) > 0.01 and all(avg(Q) <= 0.01 + 1e-12 for Q in range(q + 1, 1011))


def test_runs_break_on_gaps_and_unflagged():
    df = pd.DataFrame(dict(bucket="hold", direction="A", cyc=[0, 60, 120, 240, 300, 360], flag=[1, 1, 0, 1, 1, 1], cad=60))
    r = P.runs(df)
    assert list(r.minutes) == [2.0, 3.0]
    gap = pd.DataFrame(dict(bucket="hold", direction="A", cyc=[0, 60, 180], flag=[1, 1, 1], cad=60))
    assert list(P.runs(gap).minutes) == [2.0, 1.0]
