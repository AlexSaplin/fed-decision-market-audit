"""Run with uv run --no-project --with pandas --with matplotlib python audit.py"""
from pathlib import Path
import json, platform
import numpy as np
import pandas as pd
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent
PAPER = OUT.parents[1]/'article'
BUILD = OUT.parents[2]/'research/analysis/fed-audit/build'
EPS = 1e-12
print(platform.python_version(), np.__version__, pd.__version__, mpl.__version__)

def kalshi_fee(p,contracts):
    return np.ceil(.07*contracts*np.asarray(p)*(1-np.asarray(p))*100-EPS)/100/contracts

cols='meeting ts size yes_price yes_side mapping_valid comparable_single_leg k_open k_valid age_le_5 eligible_5 k_ts k_bid k_ask gross carry k_leg_price k_fee_1 k_fee_100 pm_fee_005'.split()
files=sorted((BUILD/'fills').glob('*.csv.gz'))
f=pd.concat([pd.read_csv(p,usecols=cols) for p in files if p.name[:10]<'2026-10-28'],ignore_index=True)
meetings=sorted(f.meeting.unique())
assert len(meetings)==14
base=f.mapping_valid & f.comparable_single_leg & f.k_open & f.k_valid & f.age_le_5
a=f[f.eligible_5].copy()
t=f[base & (f.yes_price.between(.01-EPS,.05+EPS)|f.yes_price.between(.95-EPS,.99+EPS))].copy()
assert len(a)==79488 and not a.index.intersection(t.index).size
print('parity')
for x in [f,a]:
    print(len(x), (x.ts%2==0).sum(),x.ts.nunique(), (x.ts.unique()%2==0).sum())
print('quotes',a.k_bid.where(a.yes_side.eq('BUY'),a.k_ask)[a.gross>EPS].agg(['min','max']))
def compute(x):
    assert (x['size']>0).all() and x.carry.notna().all()
    x['fee']=x.pm_fee_005.where(x.meeting.isin(['2026-04-29','2026-06-17','2026-07-29','2026-09-16']),0)
    for c,n in [('1',1),('100',100),('actual',x['size'])]:
        cost=kalshi_fee(x.k_leg_price,n)
        if c!='actual': assert np.allclose(cost,x['k_fee_'+c])
        x['zero'+c]=x.gross-x.carry-cost
        x['flag'+c]=x['zero'+c]-x.fee
    print(len(x),x.meeting.nunique(), 'fractional', (x['size']%1!=0).sum(),'under1',(x['size']<1).sum())
compute(a)
compute(t)
metrics=['gross','zero1','zero100','zeroactual','flag1','flag100','flagactual']
def counts(x):
    return {'n':len(x),**(x[metrics]>.01+EPS).sum().to_dict()}
rows={'base':counts(a),'tail':counts(t)}
for lag in [10,15]:
    rows[str(lag)]=counts(a[a.ts-a.k_ts>=lag])
for m in a.meeting.unique():
    rows['omit '+m]=counts(a[a.meeting!=m])
r=pd.DataFrame(rows).T
assert r.iloc[0].tolist()[1:4]==[4438,139,847]
r.to_csv(OUT/'counts.csv')
print(r.to_string())
print((100*r[metrics].div(r.n,axis=0)).round(4).to_string())
d=((a.k_bid+a.k_ask)/2-a.yes_price)
q=pd.DataFrame({'i':abs(d),'ii':d.where(a.yes_side.eq('BUY'),-d),'iii':a.gross,'iv':a.gross-a.k_fee_100,'v':a.gross-a.k_fee_100-a.fee,'vi':a.flag100,"iv'":a.gross-a.k_fee_1,"v'":a.gross-a.k_fee_1-a.fee,"vi'":a.flag1})
assert (q>.01+EPS).sum().tolist()==[26023,11097,4438,964,519,492,162,141,133]
quant=100*q.quantile([.25,.5,.75,.9,.95,.99]).T
quant.to_csv(OUT/'quantiles.csv')
print(quant.round(3))
draws=np.random.default_rng(20261021).integers(0,14,(10000,14))
def cluster(h):
    s=h.groupby('meeting').agg(n=('hit','size'),k=('hit','sum')).reindex(meetings,fill_value=0)
    n,k=s.to_numpy()[draws].sum(axis=1).T
    return [*np.quantile(100*k[n>0]/n[n>0],[.025,.975]),sum(n==0)]
print('gross bootstrap',cluster(a.assign(hit=a.gross>.01+EPS)))
for label,frame in [('all',f),('eligible',a),('tails',t)]:
    par=frame.assign(even=frame.ts%2==0).groupby('meeting').even.agg(['sum','size','mean'])
    par.to_csv(OUT/(label+'_parity.csv'))
print(t.groupby('meeting').fee.agg(['size','max']))
# Figure styling and series adapted from figures_r3.py
INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
BLUE, ORANGE = "#2a78d6", "#eb6834"
mpl.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "axes.titlesize": 7.5, "axes.labelsize": 7,
                     "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5, "axes.edgecolor": MUTED,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": .6,
                     "xtick.major.width": .6, "ytick.major.width": .6, "pdf.fonttype": 42,
                     "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round"})

def grid(ax, axis="y"):
    ax.grid(True, axis=axis, color=GRID, lw=.5)
    ax.set_axisbelow(True)

def save(fig, name, caption):
    p = PAPER / "figures" / f"fedaudit_{name}.pdf"
    fig.savefig(p, bbox_inches="tight", metadata={"Title": caption, "Creator": "audit.py"})
    fig.savefig(OUT / f"r3_{name}.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


# 1. weekly horizon ------------------------------------------------------------------------------------------
meet = {d["date"]: d["decision_ts"] for d in json.load(open(BUILD / "meetings.json"))}
m = pd.read_csv(BUILD / "r1_hourly_membership.csv.gz")
m = m[m.convention.isin(["original", "any_60"])].copy()
m["days"] = (m.meeting.map(meet) - m.hour_end) / 86400
WEEKS = ["22-30", "15-21", "8-14", "0-7"]
m["week"] = np.select([m.days <= 7, m.days <= 14, m.days <= 21], ["0-7", "8-14", "15-21"], "22-30")
assert (m.week.eq("0-7") == m.window.eq("0-7")).all()
m["above3"] = m.gap.abs() > .03 + EPS
wk = m.groupby(["convention", "week"]).agg(n=("gap", "size"), above3=("above3", "sum"), age_med=("pm_age_s", "median")).reset_index()
wk["pct"] = 100 * wk.above3 / wk.n
wk[['lo','hi','empty']]=[cluster(m[(m.convention==v)&(m.week==w)].rename(columns={'above3':'hit'})) for v,w in zip(wk.convention,wk.week)]
wk.to_csv(OUT/'weekly.csv',index=False)
LAB = {"original": "Registered: same clock hour", "any_60": "Aligned: within 60 s"}
fig, (a1, a2) = plt.subplots(1, 2, figsize=(4.8, 1.8), gridspec_kw={"wspace": .38})
x = np.arange(len(WEEKS))
style = {"original": dict(color=MUTED, ls=(0, (3, 1.6)), marker="s", dx=-.07),
         "any_60": dict(color=BLUE, ls="-", marker="o", dx=.07)}
for conv, st in style.items():
    s = wk[wk.convention == conv].set_index("week").loc[WEEKS]
    a1.errorbar(x + st["dx"], s.pct, yerr=[s.pct - s.lo, s.hi - s.pct], color=st["color"], ls=st["ls"], lw=1.3,
                marker=st["marker"], ms=4, mec="white", mew=.8, elinewidth=.7, capsize=0, label=LAB[conv])
    a2.plot(x, s.age_med, color=st["color"], ls=st["ls"], lw=1.3, marker=st["marker"], ms=4, mec="white", mew=.8)
for ax in (a1, a2):
    ax.set_xticks(x, WEEKS)
    ax.set_xlabel("Days before the decision")
    grid(ax)
a1.set_ylim(0, None)
a1.set_ylabel("Bucket-hours with |gap| > 3 cents (%)")
a1.set_title("(a) Share of large gaps", loc="left", color=INK)
a2.set_yscale("log")
a2.set_yticks([10, 60, 600, 3600], ["10 s", "1 min", "10 min", "1 h"])
a2.minorticks_off()
a2.set_ylim(8, 9000)
a2.set_ylabel("Median Polymarket price age")
a2.set_title("(b) Polymarket price age", loc="left", color=INK)
s0 = wk[(wk.convention == "original") & (wk.week == "22-30")].iloc[0]
s1 = wk[(wk.convention == "any_60") & (wk.week == "22-30")].iloc[0]
a2.annotate("registered", (0, s0.age_med), xytext=(4, 5), textcoords="offset points", color=INK2, fontsize=6.5)
a2.annotate("aligned", (0, s1.age_med), xytext=(4, 5), textcoords="offset points", color=INK2, fontsize=6.5)
fig.legend(*a1.get_legend_handles_labels(), loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(.5, 1.1))
save(fig, "horizon_weekly", "Share of bucket-hours with an absolute gap above three cents and median Polymarket price age by week before the decision, registered and 60-second conventions.")

# 2. costs ---------------------------------------------------------------------------------------------------
a = pd.read_csv(BUILD / "r1_ablation_sample.csv.gz")
buy = a.yes_side.eq("BUY")
a["q"] = a.k_bid.where(buy, a.k_ask)                       # Kalshi quote on the side the pair uses (YES terms)
R = float((a.carry / (1 - a.gross)).median())              # integrated funds rate, fill to settlement proxy
theta = .01
qg = np.round(np.arange(.05, .951, .01), 2)
phi_pm = .05 * qg * (1 - qg)
cases = {}
for c in (100, 1):
    phi_k = kalshi_fee(qg, c)
    for pm in (0, 1):
        cases[(c, pm)] = (theta + pm * phi_pm + phi_k + R) / (1 + R)
steps = {"(i) |price - midpoint|": ((a.yes_price - (a.k_bid + a.k_ask) / 2).abs(), MUTED, (0, (1, 1.4))),
         "(iii) directional, vs quote": (a.gross, INK2, (0, (3, 1.6))),
         "(vi) net, 100 contracts": (a.binding_pm005_c100, BLUE, "-"),
         "(vi') net, 1 contract": (a.binding_pm005_c1, ORANGE, "-")}
xs = np.round(np.arange(0, 4.001, .05), 2)
surv = pd.DataFrame({"x_cents": xs, **{k: [100 * float((v > x / 100 + EPS).mean()) for x in xs] for k, (v, _, _) in steps.items()}})
fig, (b1, b2) = plt.subplots(1, 2, figsize=(4.8, 2.15), gridspec_kw={"wspace": .45})
pos = a[a.gross > 1e-9]
assert (pos.gross>.07+EPS).sum()==61
shown=pos[pos.gross<=.07+EPS]
b1.hexbin(shown.q,100*shown.gross,extent=(.05,.95,0,7),gridsize=(37,23),mincnt=1,bins='log',cmap=mpl.colors.LinearSegmentedColormap.from_list('density',['#d6d6d6','#111111']),linewidths=0)
b1.text(.07,6.74,'61 fills\nabove 7¢',ha='left',va='top',fontsize=6.5,fontweight='bold',bbox=dict(facecolor='white',alpha=.9,edgecolor='none'))
lab = {(100, 0): "$C=100$", (100, 1): "$C=100$ + PM fee", (1, 0): "$C=1$", (1, 1): "$C=1$ + PM fee"}
for (c, pm), v in cases.items():
    b1.plot(qg, 100 * v, color=BLUE if c == 100 else ORANGE, ls=(0, (3, 1.6)) if pm else "-", lw=1.3,
            drawstyle="steps-mid" if c == 1 else "default", label=lab[(c, pm)])
b1.set_xlim(.05, .95)
b1.set_ylim(0, 7)
b1.set_xlabel("Kalshi quote used by the pair (YES price)")
b1.set_ylabel("Cents per dollar of payoff")
b1.set_title("(a) Break-even gross margin", loc="left", color=INK)
grid(b1)
b1.legend(loc="upper right", ncol=1, frameon=True, edgecolor="none", framealpha=.92, handlelength=1.8, markerscale=4, labelspacing=.25, handletextpad=.4, borderaxespad=.1, fontsize=5.8)
for k, (_, col, ls) in steps.items():
    y = surv[k].where(surv[k] > 0)
    b2.plot(xs, y, color=col, ls=ls, lw=1.3, label=k)
b2.axvline(1, color=INK2, lw=.6)
b2.set_yscale("log")
b2.set_yticks([.001, .01, .1, 1, 10, 100], ["0.001", "0.01", "0.1", "1", "10", "100"])
b2.minorticks_off()
b2.set_ylim(.0006, 150)
b2.set_xlim(0, 4)
b2.set_xlabel("Margin threshold x (cents)")
b2.set_ylabel("Fills with margin above x (%)")
b2.set_title("(b) Fills above a threshold", loc="left", color=INK)
grid(b2, "both")
b2.legend(loc="lower left", ncol=1, frameon=True, edgecolor="none", framealpha=.96, handlelength=2.2, handletextpad=.4, borderaxespad=.2, fontsize=5.8)
save(fig, "costs", "Break-even gross margin by Kalshi quote for four fee cases, and share of eligible fills with a margin above a threshold for four ablation steps.")
