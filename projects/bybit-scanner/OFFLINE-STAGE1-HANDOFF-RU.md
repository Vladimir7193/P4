# Latest handoff — offline stage1 завершён

Ветка `tasklet/event-semantics-latency-2026-12-11`, input code `01d8789957ca9650cc99f5d5887c5a70f66b121d`. Ранние checkpoints `8799aab7d022a229bb1c6771af6c58bc94a4522d` и `37eb685ec1f4dac6199d03caed6235b47a2e91b7`. Финальный commit смотреть в истории ветки.

Сначала читать `results/offline-stage1-2026-12-11/REPORT-RU.md`, summary.json, manifest.json. **18 LONG/SHORT scheduler tests OK;6 bounded runs OK**.100 symbols×45 rounds:4500 identities,4096 retained+404 evicted,0 pending eviction/unmatched/instrumentation errors; по100 mock-sent signals, одинаковые semantic payloads telemetry on/off. Это observed-prefix accounting, не recall/рынок.

В этой synthetic модели telemetry ON добавила ~3.67–3.77с CPU/run; schedule p95~89.7–93.8мс vs17.7–18.9мс OFF; max loop lag~83.5–92.8мс vs0.9–4.6мс. Snapshot+JSON~2.25MB, p95~17.9–18.7мс. Wall% confounded notifier idle sleep1s; не production SLA. Одна worker очередь, round barriers, fixed LONG setup под нагрузкой, оба направления deterministic; нет load reset/retry storm/full HTTP export/actionability256 saturation. Per-event timing raw samples не сохранены, только counts/percentiles.

Production overlay/tests/patch/TTL/filters/queue/stale policy не изменены. Initial runner nested-loop failure сохранён отдельно, исправлен test-only; независимый read-only review поймал также test-name assertion collision, исправлен до green. Full482 suite/patch equality нового прогона нет; база packaging handoff остаётся прежним свидетельством.

**Не начинать stage2 автоматически.** Пользователь разрешил только stage1. Дальше отдельное решение о stale protection semantics и/или observational overhead optimization. Не менять guards/TTL и не отправлять historical catch-up entries как актуальные. Нет server start/Bybit/Telegram/proxy/live/торговли/main/PR/merge/deploy. Работа свёрнута по budget указанию координатора с резервом для сохранения; новые прогоны не начинать без решения.
