# Independent harness review and disposition

Read-only review by a separate reviewer of first implementation found:
1. Fixed-window recv boundary could append a message after end. Retain stored evidence; replay now excludes every topic message received outside [window_start, end). Final resume caps receive timeout to remaining segment. Original recorder source is preserved, not retroactively replaced.
2. Subscription ACK and gap state did not gate reference. Added successful ACK per transport, reset on recording_gap/error/end/reset, and controls. Source-proven minute reconstruction is diagnostic ONLY; native strategy-lookback/availability conformance remains **NOT PROVEN**. Retained REST minute history does not prove native post-reconnect eligibility.
3. usable sampled before serialization/write: rename output receive→append-entry; explicitly NOT write/materialization/persistence/Scanner latency.
4. Ledger retains normalized parsed JSON, NOT original wire bytes. Malformed messages retain length only. Chunk/payload hashes verify stored normalized evidence, not upstream completeness. No wire-raw/fidelity claim.
5. Resume fail-closed on torn JSON/invalid tail; no automatic salvage claimed. Fixed clean-segment continuation reason, explicit connection budget exhausted and per-version source hashes. Kernel monotonic clock continuity assumed within this sandbox; no cross-host resume supported. Interrupted raw valid lines remain unchanged.
6. Count function-positive snapshots and unique frozen payloads separately. Native actual send pairs always zero because native pipeline is not run.

Independent review found long ask / short bid, adverse slippage direction on entry and both exits, and independent fee notionals correct. No assurance of fills/profit or strategy fidelity follows.

Added synthetic regressions for fixed receive boundary, failed/missing ACK, gap/error/end clearing, non-mutating future append and no invented missing trade slot. These are code controls, not market results.

Recheck outcome: reviewer confirmed all36 controls pass and no remaining release blocker for explicit normalized-payload smoke/post-confirm reference scope. Later label-only refinement distinguishes aggregate+setup elapsed from CPU, and marks entry_called=false when no setup; original recording sources remain versioned.
