# Ограниченная приёмка G1 перед G2 — 12.12.2026

Проверен exact branch HEAD `4a72a8873001da2bdf82496d6ed4a3f3715a8873`; diff от назначенной точки отсутствует. Прочитаны исходные CODE-PLAN, TEST-PROTOCOL, IMPLEMENTATION-AUTHORIZATION и актуальный CHECKPOINT-G1-REVIEW.

Повтор `node signal-quality-review/trendline-v01/run-g1.cjs`: **7/7 suites, exit 0**. Проверены adapter/core, pinned baseline loader и исправленный higher-low assertion: raw low72=103 действительно существует, но единственная eligible p2 ноги20→32 остаётся (56,99); frozen p0/p1/p2/A/B/ATR/plan/config сравниваются с prefix close60. Контроль lower low72=95 отдельно требует leg_consumed. Исходный HTML остаётся SHA-256 `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`.

**G1 принят только как синтетический offline regression gate T01–T12 в пределах опубликованных fixtures/seeded parity и pure-block тестов.** Это не доказательство для всех возможных OHLC, не тест browser/live доставки и не торговая готовность. Reference collector O(N²), JSON snapshot и delivery keys не являются live handler, durable ledger или G2 event IDs. Новых утверждений о долговечности либо live latency нет.

Разрешён переход к G2: отдельный authoritative JSONL/manifest, общий execution и comparator H0/T1/H1, T13–T20 на синтетике. Никаких правок исходного HTML, UI, live, Entry, Telegram, внешних отправок, видео или G3 без frozen dataset/costs/holdout. Любой найденный провал соответствующего gate требует исправления и повторной проверки, а не ослабления правил.
