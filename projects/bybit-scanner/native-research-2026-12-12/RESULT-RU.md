# Результат этапа — isolated native core

Прочитано состояние34d482c. Checkpoint62b4319; production/main/defaults не менялись. Сохранены research_pipeline.py, unchanged shadow_economics.py, test_research.py, run_synthetic_control.py и evidence. Работает более узкий isolated adapter; полный live pipeline/collector bridge **ещё не реализован**.

## Проверка
- **13 новых controls PASS** за2.439s. Positive native worker реальным setup/entry, native trade→finalizer positive, paired RR rejection/pass, incomplete/gaps/reset/unknown, missing/stale/malformed quote, native freshness, no-lookahead/dedup, separate request/prefix identity, unsafe network/notifier paths, fresh DB.
- **535 существующих candidate tests PASS** за14.652s через native run_offline_tests.py (non-loopback denied). Это offline Linux/Python3.15.1, не Windows/endurance/live acceptance.
- Два дополнительных synthetic positive controls реально повторно выполнены и сохранены с audit linkage. Один baseline-helper eligible с текущим R/R≈0.17647 (cost0), другой≈33.18816; это намеренно сконструированные controls, **НЕ два рыночных сигнала**. Детальные results и source hashes в evidence/summary.json.
- В этих двух executions admission→worker≈0.446/0.256ms, detector elapsed≈7.596/7.954ms, worker→shadow≈101.496/94.220ms. N=1 на control, включает fsync/thread/instrumentation. Не оптимизация и не SLA; MTF/send null. Timings runner не сравниваются с prior public recorder latency.
- Первый test launch не прошёл из-за отсутствия aiohttp. После установки3.14.5 initial controls выявили fixture issues: oversized fine batch выдавливал minute provenance, native reset cause code не был разрешён. Controls исправлены на bounded1200 input и stream_disconnect. Unknown не обходили. Production edge bulk put описан, не исправлен. Последний полный результат PASS, initial failures не скрыты как market failures.

## Проверенные выводы

Теперь reachability native core + shadow pair проверена не только отрицательными блокировками, но и реальным синтетическим положительным detector path. Возможно baseline safety helper eligible при плохом executable RR; runtime уже сохраняет это расхождение shadow-only на frozen signal. Но **частота на реальных сигналах неизвестна**, качество сигналов/precision/recall/profit не улучшены доказанно. Telegram enable и настоящий notifier не участвовали, поэтому helper status нельзя называть полной send authorization.

75ч minute и1ч fine — консервативный bounded research profile по cache/tail кода, не авторский/минимальный lookback. G1–G5 и full native original/candidate experiment на рынке не выполнены. Старая smoke recording не переделана в непрерывную; live calls/запись в этом этапе вообще не запускались; proxy не нужен и не использовался. Торговли и уведомлений не было.

## Продолжение

Точные команды и host/recording prerequisites — README-RU.md. Следующий шаг: отдельно проверенный public recorder→native bridge с immutable availability ledger и supervision, затем fixed warmup+holdout и original/candidate G1–G5. Adapter сейчас conformance-only с virtual now и actual local execution materialization. Не подключать его к production/start/notifier и не включать новые filters по synthetic witness. P3, встречная ликвидность, retest остаются раздельными экспериментами; источники правил Андреева не добавлялись и соответствие не заявляется.
