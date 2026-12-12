# Causal provenance correction — synthetic candidate, 2026-12-12

Base branch `scaeeer`, pinned documentation HEAD `b3a67cbe655a0726739f37ecadba46425c470bdf`; last reviewed code `73853e11d81652b70378f8490fd808cdd4d3d90c`.
Member narrow approval: provenance/tests only; fresh plan/session400/reserve40 confirmed at 12:36:47Z. No publication authority inferred; candidate awaits independent review and exact-call GitHub approval.

## Contract

- `signalIndex` remains the signal-close index used in accounting/pairing. `entry*` stays null on every unfilled trade; attempt is not a fill.
- `attemptIndex/Time/Open/Fill` describe an existing immediately-next-bar attempt, independently of successful entry. Missing signal or next bar creates no attempt. Invalid open/timestamp or gap creates an explicit attempt reference/reason but no fill; uncomputable time/open/fill is null. No search for another entry.
- `signalSource={index,barOpen,projection:'closed_bar',sourceHash}` identifies closed signal OHLC. `attemptSource={index,barOpen,projection:'bar_open',sourceHash}` identifies only known timestamp/open. For a gap the attempt fill is null because continuity failed first.
- `sourceKind` describes the event's primary source: `closed_bar`, `bar_open`, or `none`. Existing top-level `index/barOpen/sourceHash` now identifies the actual attempt for fill or attempted unfilled events. `barClose=null` for open-sourced events: never present future close availability as observed at open.
- Signal-time invalid-plan H0 rejection is signal-sourced with no attempt. Missing next-bar unfilled is likewise signal-sourced, timestamped at signal close; no fabricated attempt index/time.
- Attempted unfilled event time is max(signal-close availability, valid attempt timestamp); under admitted comparator datasets timestamps increase. Filled event time is entry open. Outcome/unknown/censored remains close-sourced with separate signal/attempt references.
- Open decision uses signal's already-closed validity, next timestamp/open, continuity, frozen plan/costs. Future HLC cannot change its identity/decision. Changed open changes attempt hash and event ID even if both decisions remain outside-plan. Run ID still hashes full dataset/module manifest, therefore later HLC correctly changes run ID.
- HLC is validated when consuming outcome observations, after open-time fill. Invalid future HLC becomes unknown/invalid_bar with entry retained, not a retraction of entry to unfilled. This is causal data-availability correction, not a trading filter. Full comparator input still requires valid closed OHLC: its dataset admission policy was NOT relaxed. Direct-execution invalid-source tests exercise the lower-level boundary.
- Valid-bar stop/target/timeout/cost arithmetic, freezePlan, native Engine, T1/H1 rules and reporting are unchanged.

## Compatibility

Ledger is **trendline-ledger/2**, detector **trendline-offline/0.1-g2.2**. v1 is rejected, never silently reinterpreted or migrated. New version intentionally changes setup/event IDs through version identity. Old artifacts remain old-version evidence. No new backward parser or migration was authorized. Manifest schema stays /1 and explicitly carries new detectorVersion/ledgerSchema plus actual module hashes. `codeCommit` remains declared_not_verified until independent post-publication association; do not cite the fixture's historical declared commit as the executed code.

## Tests and oracle independence

G1:7/7 exit0. Expanded G2:6/6 exit0: existing execution213 assertions, existing review237 checks, new causal59 checks and handwritten native lifecycle181 checks/9 cases; ledger/comparator suites also pass. Node v26.12.1. See dated evidence/stdout and exact hash manifest. The new causal oracle independently SHA256-serializes sorted `{o,t}` and checks T1/H1/H0, changed attempt open, future HLC invariance, filled identity/outcome separation, missing/invalid/gap, adverse-fill-only outside-plan, and signal-time invalid plan.

Native table uses analytical pivots20/32/56, confirmation59, horizontal crossover79 and explicit expectations, not expected=analyze. It covers confirmation-bar crossover, preconfirmation already-above/no-admission (not a fabricated cancellation), expiry, p0/p2 breach, lower-p2 reconfirmation, context replacement, gap, plan reject and no-B. Every selected prefix is checked. Existing observer retains exact original-output parity on every call. This is not a complete native pre-horizontal rejection ledger or market certification.

Historical independent probe is unchanged; its dated rerun is **5PASS/1FAIL, exit1**. Sole FAIL requires full attempted OHLC sourceHash, intentionally incompatible with causal open projection. Its old hardcoded reviewedHead/limitations are historical script labels, NOT candidate provenance or a new invariant finding. New oracle supersedes that one expectation only. Original historical results and root runner evidence were restored byte-for-byte; new results are dated here. Runners overwrite outputs, so future reruns must again be isolated.
