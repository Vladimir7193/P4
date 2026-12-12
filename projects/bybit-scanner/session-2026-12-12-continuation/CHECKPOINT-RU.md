# Draft temporal integration — НЕ готовая сборка

2026-12-12. Продолжение по разрешению Владимира. Source SHA: 12c4948afce941859bc3f606c1bd6475ee2b24e4, branch tasklet/event-semantics-latency-2026-12-11. Read FIRST prior session-2026-12-12-build/IMPLEMENTATION-CHECKPOINT-RU.md and manifest. Current changes are a REVIEW DRAFT, not an accepted fix or release. Queue not fixed. No ready ZIP.

## Reproduction
Root designated ZIP SHA256 cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca + 17 files in prior CHECKPOINT-MANIFEST overlay from fc1e42b7ac2949e5891ef157618defedddd641e4. Add implementation/temporal_slice.py and implementation/test_temporal_slice.py. Current draft replaces implementation/server.py and adds implementation/test_temporal_runtime.py. Do not use historical repository root server.py. Locally complete source/test assets retained in runtime/ next to this file, runtime/ is not a distributable archive.

Python3.15 isolated venv; aiohttp3.14.5 satisfying archive requirements. Tests via run_offline_tests.py: non-loopback DNS/socket Python guard, not OS isolation. No server.start, exchange, Telegram, proxy or trading. Dependency installation used package network separately before tests.

## Implemented draft
- Actual validated cache materialization records per-current-revision monotonic usable timestamp. Bounded index per symbol5700 matches4500 minute+1200seconds cache; universe production cap100. Expired-cache metadata pruned. Invalid rows not certified. Reconciled changed rows use put; unchanged DB archive remains unknown conservatively.
- Warm DB15s assignments explicitly remove provenance; late deletion removes revision; resets increment generation. Existing raw minute provenance can survive a stream reset, but entry requires post-boundary15s and same generation. Clock regression clears provenance; replacement index invalidates in-flight work.
- Atomic event-loop capture fixes T=latest15s close, D=monotonic_ns and chooses close<=T/current usable revision<=D. Both sync and async entry paths recalculate aggregate/setup/ATR/features/P3/SL/RR on selected raw slice. Manual setup candidates remain separate latest-known candidates. Sync supplied analysis alone cannot bypass gate.
- Post-worker guards preserve full-current-input equality plus generation/rules identity. Revalidation also catches correction-away-and-back with same final OHLC afterD. Unknown is blocked, never historical reconstructed availability.
- freeze_event takes selected inputs and records temporal bounds; it no longer claims unrelated latest minute prefix was the core calculation. Post-decision informational liquidity remains separate, explicitly non-A; no new filtering.

## Tests and limitations
- Reconstructed unchanged baseline **515/515 passed** (including prior14 primitive tests).
- **23/23 targeted temporal tests passed**: prior14 plus9 context/runtime tests. Includes boundary selection, unknown archive, rule/generation change, ABA correction, clock-domain invalidation, synchronous analysis bypass, a positive sync signal with frozen selected prefix and async unknown rejection.
- First full integration run515:22failures,18errors. Many old fixtures directly assign raw OHLC or patch current_setup, which now does not certify entry provenance and is intentionally separate from causal recomputation. NOT all failures triaged. Do not blanket-label suite failures harmless. Final rerun including9 new tests: **524 tests,19 failures,18 errors**, full-integration-524.log. Still NOT acceptance; no further triage under this budget.
- Full acceptance/canonical equality NOT passed. Need actual ingestion/WS/REST/reconciliation/DB restart tests, async positive/in-flight tests, broader clock/process/reset and capacity tests, targeted prior E2E boundary witness and no-cache-leak evidence. Need review of metadata overhead; put currently prunes bounded metadata by scanning retained tails, no latency guarantee.
- **Queue work not started**. Existing queue symbol coalescing and newest-input acceptance remain unchanged. Must implement bounded identity/admission policy without removing equality/freshness/TTL/claim/dedup or allowing stale catch-up.
- No 21min endurance matrix run. Approved scope uses deterministic functional tests, no throughput/SLA claim. Full prereregistered matrix requires separate duration/hardware/threshold decision.
- O1 notifier SQL-fault liveness and O2 ACK projection remain known P1 OUT OF SCOPE. Wave/RSI/retest/RR/trading thresholds unchanged. No profit/fidelity claim.

## Next actions
Review current diff and failing-suite traces before changing fixtures. Establish true causally materialized fixture inputs and preserve manual/setup testing intent; do not suppress failures to obtain green. Then complete temporal integration acceptance, bounded queue implementation and deterministic1/25/100symbol tests, full regressions/canonical checks. Only then clean ZIP/manifest/launch/migration/rollback docs and honest acceptance report. Unknown archived revisions must never be migrated into invented historical usability.

Budget guardrail: main-measured session from05:39:37Z, total292 recorded before checkpoint; stop new implementation around300, checkpoint by330, ceiling380. This session stops at a partial draft because guardrail reached, not because requested implementation is done. Coordinator owns current budget decisions.
