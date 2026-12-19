# Pre-registration: Fed cross-venue measurement audit

Written 2026-10-21 before the corrected analysis is run. The historical sample (14 completed meetings, Jan 2025 - Sep 2026) was already previewed in earlier work (E-080..E-084, the topic panel previews), so every historical test below is labelled **exploratory**. Observations of the 28 Oct 2026 meeting collected from 22 Oct onwards are **prospective**. Any change to a definition after this date is logged in `CHANGES.md` with the reason, before results are looked at again.

## Claims and matching

- Outcome buckets: hold, cut 25, cut 50+, hike (25+). `cut_any` (HIP-4) overlaps the others and is never counted as a separate observation.
- Exact match: same decision bucket, same meeting, same settlement event. Conditional match: equivalent only under ordinary 25 bp moves and no cancelled/rescheduled meeting; reported separately.
- YES-equivalent price for Polymarket NO-token fills: 1 - price, side flipped; verified against token metadata (outcome labels per token id).

## RQ1: horizon

On a common hourly grid over the final 30 days before each decision (decision time from the Fed calendar), with identical eligibility in both windows:
- gap = Polymarket hourly price (price-history close; last trade where price-history is missing, flagged) minus Kalshi hourly mid (yes_bid/yes_ask close), YES-equivalent, per bucket;
- eligible hour: both venues have a valid observation in the hour; Kalshi 0 < bid < ask < 1; Polymarket price in [0.02, 0.98];
- statistic: rate of |gap| > 3 cents in days 8-30 versus days 0-7.
**Threshold:** the days 8-30 rate is at least twice the days 0-7 rate. Reported pooled, per meeting, with and without the 7 May 2025 meeting, leave-one-meeting-out.

## RQ2: trade-quote margins (final 7 days)

Unit: one Polymarket fill. Join to the Kalshi quote of the latest completed minute before the fill timestamp (causal as-of join).
Eligibility: single-leg comparable claim (exact match); YES-equivalent fill price strictly in (0.05, 0.95); Kalshi market open with 0 < bid < ask < 1; quote age at most 5 minutes (sensitivities 1 and 15 minutes).
Margin for a Polymarket buy of YES at p (the other leg is buying NO on Kalshi at 1 - kalshi_bid): gross = 1 - p - (1 - kalshi_bid) = kalshi_bid - p. For a Polymarket sell of YES at p (equivalently buy NO at 1 - p; other leg buys YES on Kalshi at kalshi_ask): gross = p - kalshi_ask.
Net = gross - Polymarket taker fee (dated regime; scenarios 0 and 0.05*p*(1-p) per share where the history is unknown) - Kalshi taker fee (ceil(0.07*C*P*(1-P)) per order; bounds for C = 1 and C = 100 contracts) - carry (capital = cost of both legs, held from fill time to settlement, at the historical EFFR from FRED).
**Threshold:** net margin > 1 cent per $1 payoff in more than 1% of eligible fills. Reported pooled and per meeting, with meeting-clustered uncertainty and the small-cluster caveat. A positive margin is an observed trade-quote discrepancy, not a realised profit: the archive has no quote size and no proof that both legs were simultaneously available.

## Reporting rules

- Every meeting is reported; nothing is dropped for its result.
- The selection funnel (how many observations each filter removes) is reported next to every rate.
- Share-weighted, premium-weighted and observation-weighted versions are reported where they differ.
- No causal fee effect is claimed from the four meetings with Polymarket fees.
- Kill rules apply only to identification or data failures (for example, YES/NO mapping cannot be verified), never to the sign of a result.

## Amendment 1 (2026-10-21 19:50 MSK, before any stage-2 result was computed or seen)

Problem found during stage 1: the cancelled-meeting clauses differ on every Kalshi-Polymarket pair (E-209), so under the original wording every pair is a conditional match and the RQ2 denominator ("exact match") is empty for a reason unrelated to prices.

Change: RQ2 eligibility uses **comparable single-leg claims**: exact matches, plus conditional matches whose only conditions are (a) a move in 25 bp steps and (b) the meeting held on its scheduled date. These two conditions held at every meeting in the sample (E-213). Multi-leg constructions (sums of buckets) remain excluded. Results are reported for this set, and separately for exact matches if any exist. The cancellation-clause difference is reported as a basis risk a hedger carries, not as an eligibility filter. RQ1 is unchanged. Nothing else in PREREG changes.

## Amendment 2 (2026-10-22): prospective final-week protocol for the 28 Oct 2026 meeting

Drafted by the author, reviewed by an independent model referee (`tools/slop/runs/a2/astra_review.md`), and adopted in the referee's compact form with the exposure declaration below. Frozen with hashes in `PREREG.freeze_A2.json`; the freeze time F is recorded there.

**Exposure before F.** (1) Collector health counts from `ctl.sh check` (records, cycles, gaps, one-sided counts per venue, not per bucket). (2) Record schemas of Kalshi and Polymarket books with every value masked. (3) A coverage run of `prospective.py quality` over 21 Oct 18:00 - 22 Oct 07:55 UTC, which printed, per bucket (hold, cut25, cut50+), the number of ticks, records and valid books per venue; it showed that Kalshi cut25 and cut50+ books, and the Polymarket cut50+ book, were not two-sided in that interval. No price, spread, margin or depth of the October meeting was printed or viewed. (4) A dry run of the P2 code on the 9 Dec meeting's books that printed only invariant checks (signs, inequalities), no margins. The historical October fill output is empty because its download ended (21 Oct 11:15 UTC) before the final week began.

**Status and scope.** T = 28 Oct 2026 18:00 UTC, W = 21 Oct 18:00 UTC. Primary prospective observations lie in [max(F, 22 Oct 00:00), T); [22 Oct 00:00, T) and [W, T) are also reported, with observations collected before F labelled as collected but unexamined. Fills are classified by event timestamp. RQ1 is not tested prospectively (the collector started seven days before T).

**Claims and inputs.** P1 (replication) uses hold, cut25 and cut50+ (`cut50p` in the historical code; `cut50` in the collector table); a separately labelled extension adds hike25 and hike50+. P2 uses all five; P3 inherits P1's population. Ticker and token mappings are those of `research/collector/matched_claims.csv` at F. Composite claims and HIP-4 books are excluded. Amendment 1's conditional-match classification and exact-only reporting are kept; T, eligibility and matching are not changed because of realised outcomes (cancellation, rescheduling, unusual steps). Archive responses, metadata, EFFR and hashes are locked at 12 Nov 2026 00:00 UTC; later recoveries are supplementary. Historical extraction, duplicate validation, normalisation and analysis code are kept, with input-path, date-manifest and historical-count-assertion adaptations documented. Incomplete pagination or unresolved identification or duplicates stops the affected estimate.

**Costs.** Kalshi fee F_K(q,p) = ceil(100 (0.07 q p (1-p)) - 1e-12)/100 dollars for q contracts at price p; Polymarket fee F_P(q,p) = alpha q p (1-p), alpha in {0, 0.05}, with no further rounding. Both coefficients and C = 1, 100 are reported; the two C = 100 cases are assessed separately against the threshold, and no metadata selects between them. Other fee models are supplementary. Settlement proxy S = later of Kalshi `settlement_ts` and Polymarket market `closedTime` (event `closedTime` if absent). Carry integrates NY Fed daily EFFR over UTC day fractions, actual/365 simple interest, forward-filling unpublished days only inside the downloaded series; it applies to both premiums (not fees) from the fill time (P1) or the later response time (P2) to S. Missing or invalid endpoints or rates give NA, never zero. Venue dollars are treated at par; payoff equivalence remains conditional.

**P1: archive replication.** Keep the historical API-row unit, NO-to-YES price and side transformation, the price band (0.05, 0.95) with the 1e-12 tolerance, market-open and valid-quote gates, and the latest candle ending strictly before the fill; an invalid latest candle is never replaced by an older valid one. Report quote ages 1, 5 and 15 minutes, gross and the four net cases, exact-only results, selection funnels, and observation, share and raw-premium weights. Report whether each C = 100 case exceeds 1 percent of margins above 0.01 + 1e-12. Give counts and an unweighted 95 percent Wilson interval, labelled an IID reference without dependence-valid or meeting-level inference.

**P2: pairing and books.** Scheduled grid: 60 seconds, 30 seconds from 28 Oct 16:00 UTC. Pair identical bucket and `cyc` only; both request-response intervals must lie within the scheduled interval and before T, with a combined envelope max(t_resp) - min(t_req) of at most 5 seconds (1 and 15 seconds as sensitivities). Identical duplicate records are collapsed; otherwise the earliest response is used, then request time, path and line. No forward-filling. Polymarket response time minus venue timestamp must lie in [-1, 60] seconds (an operational lag screen, not quote age); results are repeated without it. Unchanged books retrieved on successive ticks remain eligible.
Parse native decimals, drop zero quantities, aggregate equal prices, sort numerically. Malformed or non-finite data, negative quantities, or positive-size prices outside (0, 1) invalidate a book. Primary pairs need two-sided books with 0 < b < a < 1 on both venues; empty, one-sided, locked and crossed books are excluded and counted separately. No P1 price band applies. b_K = max(YES bids), a_K = 1 - max(NO bids); Polymarket YES bids and asks. Direction A buys Polymarket YES and Kalshi NO, g_A = b_K - a_P; direction B buys Kalshi YES and implied Polymarket NO, g_B = b_P - a_K. Prices are complemented level by level without changing quantities; reconstructed NO liquidity is not added twice and cross-bucket conversions are not used.

**Margins and depth.** Report hypothetical top-price margins for C = 1 and 100, both top quantities, their minimum, and size support. For every valid pair and direction, walk the cheapest purchase levels to whole-contract totals Q, keeping fractional level quantities; with premium costs L_K, L_P,
M(Q) = 1 - [L_K + L_P + sum_j F_K(q_Kj, p_Kj) + sum_j F_P(q_Pj, p_Pj) + R(t,S)(L_K + L_P)] / Q.
Kalshi rounding is applied once per distinct consumed price, partial levels included, as a fee-accounting convention. Search every integer total within recorded depth and report the largest Q with M(Q) > 0.01 + 1e-12, or zero; also the largest Q that satisfies recorded order-size, increment and tick constraints (NA if these are missing or inconsistent). Prices are not rounded to a cent grid. Q is nominal conditional payoff; premiums are reported separately. Repeated snapshots are never summed as executable volume.

**Reporting and persistence.** Directional and either-direction hit rates, by bucket and pooled, with unit weights and 60/30-second cadence weights. Expected, observed, valid and excluded counts; empty denominators and rates with incomplete net inputs are NA. Continuous summaries: mean and empirical inverse-CDF p10, p50, p90 and max. Also spreads, signed midpoint gaps, the share of |midpoint gap| above 3 cents, gross and net distributions, gross -> fees -> carry hit rates, and top and walk support for 1 and 100 contracts. A run is a maximal sequence of positive-margin observations at adjacent scheduled ticks for one bucket, direction, fee case and C; a missing, invalid or non-positive tick breaks it. Report counts and first-to-last sampled spans (zero for singletons), flagging censoring by gaps or window edges. These measure sampled recurrence, not continuous availability.

**P3 and interpretation.** For every P1 C = 100 hit in each fee case, take the latest Kalshi response strictly before the fill and at most 60 seconds old, without skipping an invalid record. A normalised YES BUY uses Kalshi YES bids, a SELL the implied YES asks. Report the snapshot age, best quote and quantity, equality with the candle quote within 1e-12, and the quantity at the candle price; absent levels are zero, unavailable books NA. Attach same-direction P2 depth from that tick only when both responses precede the fill and are at most 60 seconds old; this is nearby displayed depth, not proof of availability at the fill price. Request durations, fetch delays, pairing envelopes and Polymarket timestamp lags are reported; none establishes clock offsets, continuous availability or realised execution.
