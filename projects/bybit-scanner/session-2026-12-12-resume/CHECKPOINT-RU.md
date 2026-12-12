# Regression continuation — НЕ release
HEAD source ba70db30090ea9dbd4efdf291ab9f1a41bcb0c62. ZIP SHA256 and all20 overlay hashes verified against saved continuation manifest. Restored runtime assets alongside this file.

Новый полный прогон 524/524 OK, Python3.15.1 / aiohttp3.14.5, run_offline_tests.py Python network guard; not OS isolation.
Реальный production regression: async manual candidate wrongly depended on 15s provenance; now its own minute/history/clock guards remain independent.
Downstream fixtures now explicitly ingest through put(), supply valid non-flat volume, and stub pure setup_7m instead of bypassing causal gate through current_setup or supplied analysis. P3 policy tests stub calculate_snapshot boundary. Unknown-input temporal tests explicitly clear fixture observations. No assertions removed. These fixture changes are NOT independent A acceptance.

Следующий шаг: separate real-engine A acceptance tests, then bounded queue and deterministic workload tests. Queue unchanged. No new ready ZIP. No network/exchange/Telegram/trading or server.start invoked; package install network preceded tests. Strategy thresholds unchanged.
