# Срочное сохранение — 2026-12-11

Код, patch, migration, benchmark и логи сохранены коммитом `2ad56f65d45c3fb7e4425fd7a366927b247cd867` в ветке `tasklet/event-semantics-latency-2026-12-11`. Main/live не менялись.

**Финальный suite: 474 tests, 1 failure (473 passed), 12.267s. НЕ готово к live.**
Падает `test_evidence_only_storage_failure_does_not_kill_notification`: ожидалось delivery='sent', получено 'revoked'. Причина ещё не исследована; нельзя считать fallback подтверждённым. Предыдущие 473 OK относятся к версии ДО последней правки. Следующая сессия должна начать с этого сбоя, независимой проверки fallback и чистого применения observation.patch. Ничего не развёртывать. Синтетический recording overhead large ~94ms, требуется отдельная operational acceptance.

Работа остановлена; дополнительных исследований не проводилось. Читать FINAL-INTEGRATION-G1-G2-RU.md и MIGRATION-G1-G2-RU.md вместе с этим статусом и results/integration-g1g2-2026-12-11/final-suite.log.
