# Продолжение: delivery-quality checkpoint

12.12.2026. Base HEAD `c82b673f916bab066e2db37a25158f2e3cf03346`, branch `tasklet/event-semantics-latency-2026-12-11`. Локально готов report/check-only пакет; **push не выполнен, approval не запрашивалось этим исполнителем**. Main/runtime/архивы/settings не менялись. До публикации этот checkpoint не существует в GitHub; не утверждать обратное.

## Читать в следующей сессии

1. `REPORT-RU.md`: прямые5приоритетов, already/proposed, причинный механизм, ограничения, real A/B criteria.
2. `PREREGISTRATION-RU.md`: сохранённый до run дизайн; `probe_delivery_economics.py`, `test_delivery_economics.py`.
3. `evidence/`:240scenario rows, byte-identical repeat,28focused/5formula tests,67manifest hashes, exact source provenance.
4. Предыдущий `quality-audit-2026-12-12/NEXT-EXPERIMENT-RU.md`: real recording G1–G5, **по-прежнему не выполнен**.

## Что новое и что не делать повторно

Подтверждён delivery policy gap: ELIGIBLE_OBSERVED_PREFIX не гарантирует сохранение minRR при hypothetical новой цене/издержках, хотя stop/target/TTL/gap veto работают.4 engine positives и240scenarios — deterministic witness, не market estimate.72eligible-under-minRR НЕ72false positives. ИсходныйRR33.2 и большие сдвиги fixture особенно ограничивают реализм. Formula near-threshold example — только арифметика, не наблюдённый signal.

Не повторять535-suite/1490-engine invariance без необходимости: выполнены прежней сессией и имеют clock-sensitive caveat. Не наращивать ledger synthetic fixtures без recording и не объявлять новый witness реальным replay. Existing p3_strict и anti-chase уже есть; MTF info-only, retest не обязательное подтверждённое правило автора.

## Следующее решение

- Опубликовать **только этот docs/checks пакет** после согласования. Повторно проверить branch HEAD=c82b673 перед push; при изменении остановиться и reconcile, не перетирать работу.
- Получить immutable recording либо отдельное разрешение read-only recorder (receive/materialization/reset/drop, quote bid/ask для economics, config/universe/metadata, warmup). Не нужны user proxy credentials.
- Пройти ticket-aware conformance; затем сначала shadow economics + latency profile. Любое изменение рабочего кода и thresholds отдельно согласовать.
- При успешных prerequisites — один A/B change за раз; P3 strict отдельно от liquidity/retest; independent labels, chronological untouched holdout, costs и recall/unknown/coverage рядом с precision. Не обещать profit/fidelity/SLA.

Известные O1/O2 delivery durability/liveness не закрыты. Windows/live WS/endurance/notifier tests не запускались здесь. Все документы и скрипты — исследования, не release. Точный состав commit и SHA256 файлов см. `COMMIT-MANIFEST.json`; commit message предлагается `docs: delivery-quality priorities and offline executable-RR sensitivity witness`.
