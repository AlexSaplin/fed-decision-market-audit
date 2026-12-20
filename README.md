# Fed-decision markets | Replication materials

This repository accompanies *Measuring Cross-Venue Price Gaps in Fed-Decision Markets*. It covers fourteen historical FOMC decisions and an October 2026 prospective observation. The empirical unit varies by analysis. A gap between recorded prices does not establish a realised trade.

## December faculty edition · v1.1.0

This release adds [second-round calculations](revision/work/round2) for the shortened paper. The original [contract map](revision/supplement/contracts.csv), [post-freeze patch](revision/supplement/post-freeze.patch) and historical protocol remain unchanged. The [clock note](revision/supplement/clock-note.md) identifies the external review.

* Tables 2, S3 and S13 use 107/3,256 early and 4/978 late when every leg requires a fill within 60 seconds. The source and regression script recomputes matched-source counts, meeting resampling, activity composition, sign flips, CR1 and CR2 standard errors and Satterthwaite degrees of freedom. The aligned CR2 standard errors are 3.08 points overall and 0.80 without May. These are exploratory checks.
* Table 3 and Appendix F compare floating-point and decimal thresholds. At one cent plus one microdollar, 3,509 gross observations remain, with net counts of 847 and 492 for 100 contracts. The program also checks the lag and tail filters.
* The harmonised map has 41 completed pairs plus three October pairs. The separate October screen includes two additional hike sizes. The October file contains timestamps from the later extract. The capacity file contains daily counts of qualifying Kalshi–Hyperliquid crossings and how many showed 100 units on both sides. The check recomputes crossings from quote records and reconciles the daily counts. Only the aggregate capacity counts are distributed, so independent reconstruction of displayed quantities needs the original books.

## Reproduction

From the repository root on a machine with Python 3 and uv, the following command verifies the manifest, restores the analysis inputs into a temporary directory, runs the checks and records output in verification.log. The first run may download the pinned Python and numerical packages. It makes no requests to trading venues and requires no account.

```sh
python3 verify.py
```

The check compares regenerated numerical outputs, verifies the two pre-rewrite file hashes and checks the paired-hour counts and three-venue support. Diagnostic plots are regenerated in temporary storage. The log identifies the first failed check. Supply code and input files together. SHA256SUMS covers the release payload.

## Registration and source history

- [Protocol with amendments](research/analysis/fed-audit/PREREG.md) and [October 22 freeze](research/analysis/fed-audit/PREREG.freeze_A2.json)
- [Recovered pre-rewrite source and tests](revision/supplement/frozen), [unified diff](revision/supplement/post-freeze.patch) and [scope of comparison](revision/supplement/provenance.md)
- [Prospective implementation](research/analysis/fed-audit/prospective.py) and [test suite](research/analysis/fed-audit/test_prospective.py) used for the later analysis. These historical scripts document the pipeline. Their original full order-book inputs are outside this release.

The registration covered the design. Code changed after the freeze. The prospective fill preparation ran before the pre-result entry, with counts displayed. Three descriptive outputs were added after initial inspection. The historical tests and the later sensitivity work are exploratory.

## Data and scope

[Contract map](revision/supplement/contracts.csv) contains 65 conditions. Read token IDs as strings. Restrict comparable_single_leg to True for 44 conditional matches. For baskets, sum distinct legs within meeting and bucket without repeating shared tickers. The latest_utc columns add October closing proxies to the historical snapshot. Settlement proxies do not identify cash availability.

[Hourly comparisons](revision/work/hours), [fill diagnostics](revision/work/fills) and [prospective checks](revision/work/prospective) use derived observation panels. The [three-venue extension](revision/work/extension) sums asks separately from bids. The [Newey–West check](revision/work/dependence.py) uses pooled ratio scores by scheduled interval and Bartlett weights over 29, 59 and 119 lags. Zero-event cases are labelled NA. These are within-window sensitivities.

[API checks](revision/work/api) compare a saved [April event-volume response](https://data-api.polymarket.com/v2/live-volume?event_id=75478) with time and size pairs around the [exchange migration](https://docs.polymarket.com/changelog/predictions). The public April inputs retain epoch seconds and share counts only. The six-field reconciliation is reported in [April counts](revision/supplement/april.csv). The October check compares archived history with prior midpoints and fills on the observed subset. It cannot establish the legacy server algorithm.

This is a replication from prepared observations. It excludes private logs, participant identifiers, transaction hashes, most raw responses and unrelated source files. The check does not recreate collection, verify external metadata independently or estimate available capacity from historical fills.

## Supplementary checks of timing and prices

The files under revision/work/api include overlap.csv.gz, a pre-merge panel of token histories for the final seven days before each of 14 decisions. Within each condition and frequency, observations are keyed by Unix second. The grain script compares hourly values with minute snapshots and with arithmetic means over (t − 3600, t] when that window contains 60 points. The October script uses the last book received strictly before each history observation within five seconds, with a unique YES-equivalent price in the most recent preceding trade second at five decimal places. For absent bids the mid column tests half the ask. No missing bid is treated as executable. The last two columns count matches restricted to cases in which the two candidate prices differ by more than 0.00001.

The clock script under revision/work/extension tests the relative timestamp screen and the sensitivity of P1 counts to display rounding. The collector documentation describes NTP synchronisation. The contemporaneous readiness review (section 3.9) records that no independent offset measurement was made. Relative bounds assume a fixed offset and chronological book timestamps. For a snapshot lag allowance of D milliseconds, subtract D from the lower endpoint. No maximum D or UTC accuracy is asserted. The one-second perturbation changes only the lag screen, holding the acquired books and scheduled sample fixed.
