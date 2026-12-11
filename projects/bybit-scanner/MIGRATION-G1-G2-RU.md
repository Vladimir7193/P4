# G1/G2 — миграция, retention и ограничения

Это offline-validated исследовательский overlay, **не разрешение deployment/live**.

## Миграция и обратная совместимость

`mtf_snapshot.init_schema` идемпотентно добавляет таблицу `mtf_assessment_inputs`, UNIQUE(table_name,record_id), immutable UPDATE trigger и два parent-delete triggers. Старые таблицы/колонки/поля не меняются, legacy payload не достраивается. Новые projection поля setup_timeframe_m, setup_last_complete_bar_close_at, mtf_reference, mtf_assessment для legacy равны null. Старые observed_times.bar_close_at, mtf_reference_price и notification fields сохраняют прежнюю семантику. Для 7м кандидатская reference остаётся последней закрытой 1м ценой; signal reference — существующая 15с confirmation, не исполнимая цена.

До любой разрешённой установки: остановить процесс; сделать согласованную backup всей DB SQLite backup API или offline копию вместе с существующими WAL/SHM по правилам SQLite; отдельно backup кода/settings без публикации секретов. Проверить копию и migration на ней, свободное место и restore. Здесь установленные DB/settings не трогались.

Atomicity: result payload + immutable evidence row + retention deletion в одной SQLite transaction, commit до изменения in-memory data. Tests моделируют close до commit (оба отсутствуют), reopen после commit (оба сохранены), injected UPDATE abort (ни result, ни snapshot), parent deletion/id reuse. Это simulated process-loss, не настоящий power-loss/fsync fault injection. SQLite durability зависит от settings/filesystem/hardware.

Rollback: остановить процесс, backup нового состояния; предпочтительно restore согласованного pre-migration backup и прежнего overlay. Простой возврат старого server оставляет дополнительную таблицу/triggers и новые JSON поля — это не проверенный полный rollback. Если осознанно сохранять новые данные со старым кодом, удаление новой evidence table допустимо только после удаления трёх MTF-specific triggers, не observation triggers, и отдельной проверки. Автоматического destructive rollback нет.

## Retention

Итоговая политика: последние **256** assessment rows, максимум **2 MiB** canonical JSON каждая; <=512 MiB логических evidence JSON. SQLite pages/index/freelist/WAL, исходные event payload/journal/prefix и временные allocations **не входят** в bound. SQLite file не обязан уменьшаться после eviction; VACUUM/checkpoint только offline по отдельному обслуживанию, не product hot path. Event deletion удаляет его evidence. Старые ссылки/hash остаются в payload, availability в records становится not_retained. Oversize: result и hash сохраняются, capture=not_stored_size_limit, полного snapshot/replay нет; не заявлять full coverage. Initial checkpoint имел 1000x512KiB; random-OHLC large fixture 585304 bytes показал, что cap слишком мал. Изменены caps, общий logical bound остался512MiB. 256 событий — не обещание срока хранения в днях, зависит от потока.

## Что именно воспроизводится

Захватываются до to_thread точные t/o/h/l/c native 60/240 и recent в исходном порядке, price/direction/as_of, фактические runtime constants (включая grace), SHA неизменённого MTF модуля, schema, Python runtime, source/duration recent и cache/fetch/no_session+observed_at metadata. Формула вызывается на detached объектах этого snapshot; объем v не участвует и не сохраняется. Hash связывает inputs+metadata с result/outcome. Это integrity, не подпись, не аттестация процесса и не доказательство исторической доступности данных при detection. Не сохраняются Telegram/proxy credentials или config целиком.

Operational timeout/error не выдаётся за formula replay; частичная acquisition metadata — не полный исторический input. Capture failure не блокирует сам расчёт: outcome calculated_inputs_not_captured, replay отклоняется. Formula unavailable при пустой/плохой истории отдельно calculated и воспроизводим. Уже enriched payload не пересчитывается. Replay — API Python `mtf_snapshot.replay(evidence)` для доверенного local artifact, не hardened parser для произвольного внешнего JSON; несовпадение schema/hash/algorithm/constants/result отклоняется.

Existing `/api/evidence-export` дополнен mtf_assessments/retention, новых endpoints/UI нет. Экспорт может быть большим: не выполнять регулярно под live нагрузкой без отдельного измерения. Trading functions/rules, labels/gates, queue/TTL/retry и fetch количество не изменены.

## Нагрузка и эксплуатационный gate

`benchmark.json`/`tools/benchmark_mtf_snapshot.py`: Python3.13.5, SQLite3.46.1, temp filesystem, deterministic random walk, 30 записей на сценарий, DELETE/WAL synchronous FULL. Измерение capture+detach+envelope+persist+commit, время самой неизменённой формулы исключено; baseline — прежний JSON result UPDATE+commit, не весь Scanner.

- 80+80 native /0 recent: JSON18317bytes; recording p50 4.02ms DELETE /3.70ms WAL против baseline0.21/0.13ms.
- 600+600 native /3000 recent: JSON585304bytes; recording p50 93.65/93.90ms, p95 97.01/101.85ms против baseline0.19/0.11ms.
- Large DELETE DB после30 rows17.63MB; WAL DB16.45MB + WAL4.28MB на момент измерения. Это не forecast production диска.

Overhead измерим и может задерживать event loop/уведомления: serialization/hash/SQLite синхронны. **100-pair load/live scheduling/production disk не проверены; эксплуатационная приемлемость не установлена.** До live нужны representative throughput/burst/retention/export tests на целевой машине и отдельное решение, возможно bounded background writer без изменения order/crash semantics. Сейчас это gate, не скрытая оптимизация/выпуск.

Качество сигналов, precision/recall, прибыльность, точные авторские правила, live latency/delivery/read/fill не доказаны. Текущие100 candidates не использованы для tuning/holdout.


## Финальная resilience правка

Evidence-specific assessment/persist/commit failure откатывает evidence transaction и сохраняет result прежним небольшим UPDATE с capture=not_stored_observation_failure и null hashes. Это отсутствие evidence, не успех capture; global DB failure может по-прежнему сорвать прежний result write. Последняя правка сделана до budget stop, требует отдельного independent review.
