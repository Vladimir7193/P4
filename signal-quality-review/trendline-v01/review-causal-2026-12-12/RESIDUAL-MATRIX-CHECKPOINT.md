# T13–T20 residual matrix / STOP checkpoint

Status: **G1 technical PASS; G2 remains PARTIAL / STOP; G3 NOT RUN**. Candidate not yet independently reviewed or committed. No signal-quality, profitability or full strategy/author-method compliance conclusion.

| Item | New/current synthetic evidence | Residual limitation |
|---|---|---|
|T13 schema/identity|Ledger v2 explicit signal/attempt projection; strict version/source fields; whitelist/integrity/seq tests pass|No v1 migration, distributed store or live exactly-once guarantee|
|T14 durable journal/restart|Existing fsync/short write/fault/restart/correction/idempotence + CLI certificate tests pass|Local filesystem only, not production/live certification|
|T15 signal→attempt→fill|T1/H1/H0 open-source hash/ID, changed open, future HLC, missing/gap/invalid, invalid-plan at signal, raw/adverse outside-plan; entry null for unfilled|Synthetic fixtures only; comparator requires valid historical datasets, direct execution tests cover invalid future observations|
|T16 frozen plan/costs|Existing 213-assertion execution suite retains hand arithmetic; no plan/cost rule changes|No empirical cost model calibration|
|T17 barriers/ambiguity|Existing entry/later stop/target/both stop-first cases unchanged|OHLC order unknown; no intrabar reconstruction or MAE/MFE method|
|T18 horizon/missing|Existing79/80/81, postfill gap unknown/censor; explicit invalid future HLC fill→unknown|No native receive timestamps or live-latency inference|
|T19 arm/lifecycle|New handwritten9-case native table181 checks, prefix checks; prior parity/denominator/no-B tests retained|Not full native pre-horizontal rejection ledger; no market arm comparison; policies differ beyond slope|
|T20 reproducibility/metrics|New causal oracle59 checks; G1 7/7 and expanded G2 6/6; dataset/module hashes/CLI/fault/accounting/missing metrics pass|Uncertainty and MAE/MFE methods unselected/unimplemented; no frozen market/holdout dataset run; fixture codeCommit declared only|

## Publication sequence proposal (not executed)

1. Code commit: `fix(research): separate causal entry-attempt provenance from signal source` — ONLY research-execution.js, event-ledger.js, compare.cjs.
2. Independently associate fetched code-commit remote bytes with candidate module hashes, rerun pinned isolated snapshot if necessary; then test/evidence/checkpoint commit: `test(research): pin causal provenance and native lifecycle regressions` — changed tests/runner + new dated review tree. Preserve first/second association in final doc. Current hash manifest records pending codeCommit deliberately; do not invent a future SHA.
3. Exact-call approval required per push; recheck branch HEAD immediately beforehand. If branch diverges STOP/reconcile; never overwrite intervening work. No GitHub write performed by implementation worker.

Unchanged: original HTML SHA256 `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`; native observer, all original trading rules, reporting, UI/live/Entry/Telegram, market fetching. No proxy credentials used/saved, no videos revisited, no G3. Keep ≥40 session reserve. Independent reviewer must challenge causal event payload as well as primary hash, test invalid-plan/no-attempt semantics, handwritten lifecycle expectations and unchanged historical bytes before publication.
