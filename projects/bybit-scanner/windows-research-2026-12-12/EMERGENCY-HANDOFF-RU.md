# EMERGENCY HANDOFF — WIP NOT READY

User requested immediate preservation after credits exhaustion. STOPPED, no further changes or experiments.

Baseline native adapter commit: 9841b436d011070749050862fd4fca17b59e3828. Windows-stage draft source is saved here, including bundled candidate Python core, research adapter/economics, new live_bridge.py, run_live.py, export_results.py, requirements.txt, SETUP/RUN/EXPORT BAT scripts and synthetic integration controls.

Executed: 16 offline integration tests PASS (2.645s), evidence/bridge-tests.log. Tested positive bridge→native trade/finalizer/worker→signal→shadow RR using synthetic complete market and no setup/entry stubs. Linux only, Python3.15.1/aiohttp3.14.5. NO live network smoke, NO Windows runtime test, NO full warmup/endurance. Independent review failed to run due credits_exhausted, not completed.

NOT READY FOR USER RUN. No final Windows distributable ZIP or Russian operating guide completed; no live-ready claim. The code is an unreviewed draft. Planned behavior: public-only time/kline REST4500closed-minute bootstrap; WS trade/kline/BBO ACK; native finalizer/worker; 240fine warmup; fresh run per restart; audit/input ledger and export. No trades/notifier/auth API keys intended. Secrets/proxy not used/saved. Production/main untouched.

Exact continuation: review live_bridge/run_live lifecycle, ACK timeout, bootstrap failures and clock/reset/gaps, status warmup counts (must filter post-boundary fine), safe task shutdown, output integrity/export and Windows BAT/dependency support. Re-run controls after fixes. Review strictly public endpoint whitelist/no notifier/order reachability. Then bounded public live smoke if authorized/connectivity permits (not full warmup), preserve honest limitations. Build clean Windows ZIP and source/artifact manifests + hashes; test unpack/import/offline controls, document >=1h uninterrupted live15s after ACK/reset plus4500closed-minute REST history. Only then deliver ZIP. Full notifier/MTF/original-candidate replay remains outside current draft.

Local recovery mirror: /tasklet/drive/projects/p4/windows-research-work/
