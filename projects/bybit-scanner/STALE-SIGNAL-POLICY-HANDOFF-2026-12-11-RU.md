# OBSERVED_PREFIX — актуальный handoff 11.12.2026

Режим согласован Владимиром; старое «proposal до согласования» неактуально. Реализация и offline validation выполнены в ветке `tasklet/event-semantics-latency-2026-12-11` поверх input `f47f2e520d4a6d6164977fee647891dac9d8c940`; первый checkpoint `1ed3257596e81c3a09589c18f34bee0b7aaeb5e6`. Код, тесты и canonical patch: **795e9767f311a5ae885442c61347bffbc69d0cab**. Этот handoff сохраняется отдельным docs-only commit поверх него; фактический HEAD смотреть в истории ветки.

Читать `results/observed-prefix-2026-12-11/REPORT-RU.md`, manifest.json, full-suite.log, targeted.log. 19 focused/501 full OK; canonical patch --fuzz=0,78 selected assets exact equality. Frozen levels, inclusive touches after trigger-close, both/order unknown, closed-prefix hold, open partial veto, tail_unknown, pre/final gate, durable eligibility/attempt/CAS, original TTL/429 recheck/unknown no retry, dedup preserved. Detector/engine unchanged.

Не все crash/DB-after-ACK/multiprocess/race permutations доказаны; отчет перечисляет ограничения. Нет network-write freshness guarantee, рынка/торговли/уведомлений/deploy. Следующая задача только после отдельного решения и нового/остаточного бюджета; оптимизация telemetry отдельно. Старые stage1 результаты не заменяют новые19/501, и новые тесты не market SLA/recall.
