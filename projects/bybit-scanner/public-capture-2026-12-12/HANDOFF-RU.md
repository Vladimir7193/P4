# Continuation — public capture 2026-12-12

Read `REPORT-RU.md`, `PREREGISTRATION-RU.md`, `OPERATIONS-RU.md`, `REVIEW-RU.md` first. This is research-only; main/runtime/settings/defaults untouched. All outputs belong ONLY on `tasklet/event-semantics-latency-2026-12-11`.

## Verified / do not redo unnecessarily
- Baseline756d4da:12 added docs/check files against c82b673;28+5 tests PASS; synthetic240 witness byte-identical (not accuracy).
- Fixed360s BTCUSDT public normalized-payload smoke:3814 events,3074 BBO,1977 individual unique trades; two explicit gaps168.709s/32.586s; not full coverage.
- Offline ledger integrity PASS.36 harness controls PASS; independent review fixes/recheck done. Two semantic repeats identical except named elapsed fields.
- Four source-proven post-confirm reference snapshots, no engine positives in either original/candidate.20 diagnostic closes,4 reconstructed/16 unknown. Native pipeline NOT run; native signal/send pairs N=0. No precision/recall/profit improvement conclusion, no production queue/MTF latency measurement.

## Sources and reproduction
`evidence/capture/manifest.json` hashes3 immutable ledger chunks. `evidence/reproducibility.json` stores window, versions and source-by-transport hashes. `capture_public_v1.py` and `resume_capture_v1.py` are actually executed recorders. `capture_public.py` v2 is a future safety refinement, NOT source of this recording. `resume_capture.py` finalizer recorded clean continuation after the fixed end and did not reconnect. Do not rewrite ledger to make it look continuous.

From a repository checkout at this branch:
```sh
# Download original archive via existing GitHub access; do not start Scanner.
python projects/bybit-scanner/prepare_worktree.py --source Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip --destination /tmp/candidate
mkdir /tmp/original
unzip -q Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip -d /tmp/original
cd projects/bybit-scanner/public-capture-2026-12-12
python -m unittest -v test_public
python replay_public.py --capture evidence/capture --original /tmp/original/Bybit-Scanner-MANUAL-MTF --candidate /tmp/candidate/Bybit-Scanner-MANUAL-MTF --output /tmp/replay
```
Replay is offline; parent/workers deny socket/DNS, no server imports or notifier/order paths. Recorder dependencies requests2.34.2/websocket-client1.9.2; Python3.15.1 used. Ledger/economics replay otherwise stdlib except test importing recorder dependencies. No proxy needed for replay. Proxy runtime env can be used only for newly authorized public capture; never serialize it or original incoming message.

## Resume decision
First decide whether to schedule a reliably supervised continuous capture and native ticket-aware adapter. The prepared short reference is NOT that adapter. Required: stable lifecycle/no gaps, recorded raw wire bytes if fidelity claimed, time samples, full warmup for strategy dependencies, unknown/censored denominator, same receive inputs, original/candidate native isolation. Do not add synthetic fixtures to make actual-positive N look nonzero. RR formula is ready for future actual positives but not deployed. P3/liquidity/retest remain separate and disabled.

Checkpoint commits before final package:9a9fa51 (prereg),3a05bb8 (implementation). Final commit URL will be returned to coordinator; locate branch HEAD for immutable final package. Work stopped after saving meaningful results, not by consuming400-credit ceiling.
