"""Second-round checks on saved extracts. No exchange requests."""
from pathlib import Path
import pandas as pd, numpy as np

folder=Path(__file__).resolve().parent
root=folder.parents[2]
build=root/"research/analysis/fed-audit/build"
c = pd.read_csv(root/"revision/supplement/contracts.csv")
print(c.groupby("meeting").comparable_single_leg.sum())
print(
    c[c.pm_atom.str.contains("hike")][
        ["meeting", "pm_atom", "kalshi_tickers", "comparable_single_leg"]
    ].to_string(index=False)
)
print(((c.k_settlement_ts - c.decision_ts) / 60).groupby(c.meeting).agg(["min", "max"]))
g = pd.read_csv(build / "r1_hourly_original.csv.gz")
g = g[g.completed]
print(
    pd.crosstab(g.has_pm, g.has_k),
    g[~g.has_pm & ~g.has_k][["meeting", "bucket", "hour_end"]],
)
b = pd.read_csv(root/"revision/work/prospective/books.csv.gz")
w = (
    b[b.bucket == "hold"]
    .pivot(index="t", columns="venue", values=["bid", "ask", "req", "resp"])
    .dropna()
)
w = w[w.resp.max(axis=1) - w.req.min(axis=1) <= 5]
print(len(w))
for v in ["hyperliquid", "polymarket"]:
    d = w.bid[v] - w.ask.kalshi
    x = w[d > 0.01 + 1e-12]
    print(
        v,
        len(x),
        sum(w.bid.kalshi - w.ask[v] > 0.01 + 1e-12),
        sum(abs(d - 0.01) <= 1e-12),
    )
    print(
        x.bid[v].value_counts().head(),
        x.ask.kalshi.value_counts().head(),
        x.bid.polymarket.value_counts().head(),
        d[x.index].quantile([0, 0.5, 0.95, 1]),
    )
    print(
        "joint",
        sum((x.bid.polymarket == 0.94) & (x.ask.kalshi == 0.93)),
        sum((x.bid[v].round(2) - x.ask.kalshi) > 0.01 + 1e-12),
    )
cols = "meeting ts size yes_price yes_side mapping_valid comparable_single_leg k_open k_valid age_le_5 eligible_5 k_ts k_bid k_ask gross bucket net_pm0_c100 pm_fee_005 k_age_min".split()
f = pd.concat(
    [
        pd.read_csv(p, usecols=cols)
        for p in sorted((build / "fills").glob("*.csv.gz"))
        if p.name[:10] < "2026-10-28"
    ],
    ignore_index=True,
)
e = 1e-12
a = f[f.eligible_5]
for m, y in f.groupby("meeting"):
    if m < "2026-04":
        continue
    t = y[
        (
            y.yes_price.between(0.01 - e, 0.05 + e)
            | y.yes_price.between(0.95 - e, 0.99 + e)
        )
    ]
    print(
        m,
        len(y),
        len(y[y.yes_price.between(0.05 + e, 0.95 - e)]),
        len(t),
        t.bucket.value_counts().to_dict(),
        sum((y.yes_price < 0.01 - e) | (y.yes_price > 0.99 + e)),
    )
    for j in [
        "mapping_valid",
        "comparable_single_leg",
        "k_open",
        "k_valid",
        "age_le_5",
    ]:
        t = t[t[j]]
        print(j, len(t))
        if j == "k_open":
            print(t[["k_bid", "k_ask", "k_age_min", "yes_price"]])
for z in [
    a.gross,
    a.gross.round(10),
    np.where(a.yes_side == "BUY", a.k_bid - a.yes_price, a.yes_price - a.k_ask),
]:
    print("gross", [(sum(z > j + 1e-12), sum(z > j + 1e-9)) for j in [0, 0.01]])
print(a.loc[(a.gross - 0.01).round(10) == 1e-9, "gross"].map(repr).value_counts())


x = a[(a.gross > 0.01 + e) & (a.gross.round(10) <= 0.010000001)]
print("boundary", len(x), x.meeting.value_counts())
r=x[["yes_price","size","ts"]].rename(columns={"yes_price":"price"})

q = r.price * r["size"] * 1e6
print("distance to micro", abs(q - q.round()).describe())
net = a.net_pm0_c100 - a.pm_fee_005.where(a.meeting >= "2026-04", 0)
for i in [0, 10, 15]:
    for ok in [(a.ts - a.k_ts >= i), (a.ts - a.k_ts < i)]:
        print(
            "lag",
            ">=" if ok.sum() > 40000 else "<",
            i,
            ok.sum(),
            sum(a.gross[ok] > 0.01 + e),
            sum(a.net_pm0_c100[ok] > 0.01 + e),
            sum(net[ok] > 0.01 + e),
        )
assert (
    len(x) == 420
    and len(r) == 420
    and (abs(q - q.round()) <= r["size"] * 5e-5 + 1e-6).all()
)
print("net strict", sum(a.net_pm0_c100 > 0.01 + 1e-9), sum(net > 0.01 + 1e-9))
from decimal import Decimal as D, ROUND_HALF_UP

prices = [(D(str(p)), D(str(s))) for p, s in zip(r.price, r["size"])]
residuals = [abs(p * s - (p * s).quantize(D("0.000001"))) for p, s in prices]
print("Exact decimal maximum absolute cash residual (USD)", max(residuals))
print(
    "Within 0.5 unit of last price digit",
    sum(res <= s * D("5e-11") for res, (p, s) in zip(residuals, prices)),
)
print(
    "Reproduced from microdollar cash rounded half up",
    sum(
        ((p * s).quantize(D("0.000001")) / s).quantize(
            D("1e-10"), rounding=ROUND_HALF_UP
        )
        == p
        for p, s in prices
    ),
)
assert len(w) == 6652 and len(a) == 79488 and sum(c.comparable_single_leg) == 44
assert sum(~g.has_pm & ~g.has_k) == 3
assert sum(a.gross.round(10) > 0.010000001) == 4018 and sum(a.gross > 1e-9) == 17847

x=w[w.bid.hyperliquid-w.ask.kalshi > 0.01+1e-12].copy()
capacity=pd.read_csv(folder/"capacity.csv").set_index("date")
counts=pd.Series(pd.to_datetime(x.index,unit="s",utc=True).strftime("%Y-%m-%d")).value_counts()
assert counts.to_dict()==capacity.crossings.to_dict()
assert (capacity.both_ge100<=capacity.crossings).all()
assert capacity.both_ge100.sum()==1778 and len(x)==2077
print("Displayed capacity from daily summaries",capacity.both_ge100.sum())
spread=x.bid.hyperliquid-x.ask.kalshi
assert round(100*spread.median(),3)==1.411
assert sum(spread>=0.02-1e-12)==177
print("Median gross cents and whole-cent crossings",round(100*spread.median(),3),sum(spread>=0.02-1e-12))
micro = [sum(v > .010001) for v in (a.gross, a.gross.round(10), a.net_pm0_c100, net)]
print("One microdollar over a cent, raw and decimal gross, net base and flagged",micro)
assert micro == [3509,3509,847,492]
hist=c[c.comparable_single_leg & c.meeting.ne("2026-10-28")]
october=pd.read_csv(folder/"october.csv")
for group,expected in [(hist,41),(october,5)]:
 assert len(group)==expected and (group.pm_settlement_ts>group.k_settlement_ts).all()
 print("PM closed later",expected)
