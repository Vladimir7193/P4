# Observational accounting v1 — implementation/handoff, 11.12.2026

Пользователь выбрал «Добавь учёт без изменения сигналов». Реализован **минимальный bounded process-local observational слой** в canonical branch. Это НЕ deployment-ready release: полная интеграционная/нагрузочная проверка и пересборка observation.patch не выполнены до бюджетного stop.

## Что изменено

- `implementation/scan_observation.py` — новый изолированный модуль без сети/DB/background tasks. Максимум 4096 retained identity records/scopes/generation counters и 256 attempt observations. Identity: run_id, symbol, generation, boundary, rules_hash, bar_close_at. Export содержит rows, cumulative attempt-stage counters, retained outcomes, evaluated flag, ages, eviction/unknown/error counters.
- `implementation/server.py` — best-effort `scan_observe` с exception isolation; schedule/start/computed/accepted/discarded/guard/error/cancel hooks, stream-reset generation hook. Дополнительное поле `scan_accounting` в существующем `/api/latency-export`.
- Перед уже существующей signal Telegram attempt добавляется отдельная observational запись age + latest retained closed-price reference + stop/target traversal по **последующим закрытым** retained 15с OHLC. Неиспользованные/open bars не учитываются. Ненаблюдённый traversal = null/unknown, не «сигнал активен». Никакой новой rejection/отправки/изменения сообщения.
- `implementation/test_scan_observation.py` — 8 pure unit tests. `results/accounting-2026-12-11/` — 7 scheduler/failure-isolation tests, outputs, structural checker и hashes.

## Гарантируемый scope учёта

Universe начинается с первого **latest observed** closed prefix каждого scope при scheduling/start; далее берутся новые закрытые bars, которые ещё присутствуют в retained history. Это НЕ все exchange closes, не causal replay и не доказательство recall. Initial history не превращается в тысячи фиктивных expected evaluations. Rule change/stream generation — новый scope. Одно prefix identity может иметь несколько attempts; minute-only retries не удваивают expected identities. Последний outcome строки и cumulative attempt stages — разные знаменатели.

`superseded_before_start` различается от `discarded_after_compute`; в последнем случае positive может быть вычислен, но не сохранён как baseline. Snapshot acceptance не означает наличие entry/запись сигнала: это только исход async snapshot guard. Раздельные discard reasons: minute/rules/symbol/boundary/seconds-or-repair. Repair/new close внутри seconds пока объединены в один reason (не выдумывается причина без provenance).

State хранится только в памяти процесса; restart очищает его. Нет schema migration и нет добавленных SQLite writes. Export надо сохранять до restart. Retention/saturation явно отражаются counters; это ограничение coverage, не полная история. Scope evictions могут начать новый observational baseline. Generation capacity failure fail-open, отражается instrumentation_errors; не блокирует scanner.

## Реально выполненные проверки

1. `python accounting_scheduler_tests.py /absolute/source-dir /absolute/scheduler-results.json` — **7 tests OK**, 0.095с. На настоящих AST-extracted методах server + entry_15s + SQLite harness: шесть прежних расписаний сохраняют baseline rows (1/0/0/1/1/0), accounting различает queued/in-flight miss, repeated/minute retry имеет одну identity и два attempts. Отдельный injected register failure не мешает записи baseline сигнала.
2. `PYTHONPATH=implementation python -m unittest -v test_scan_observation` — **8 tests OK**, 0.001с: bounded retention, duplicate identity, reset/rules separation, explicit terminal/error states, closed-only LONG/SHORT actionability и attempt eviction.
3. `python verify_observation_only.py baseline-server.py implementation/server.py structural-invariance.json` — **PASS**: AST всего server совпадает с исходным после удаления строго перечисленных telemetry additions. Это подтверждает отсутствие структурных изменений исходных gates/filters/entry/dedup/TTL/ordering/text/notification policy, но НЕ timing invariance.
4. `python -m py_compile implementation/scan_observation.py implementation/server.py` — PASS до focused tests; эти модули успешно разбирались и после final hooks при AST tests.

Scheduler harness не импортирует/не запускает server, higher-TF setup/observation freeze/manual-candidate sink замоканы, минимальная SQLite schema. Эти 15 tests не заменяют полный scanner suite, миграции, браузер/Windows, production import/bootstrap, operational export HTTP, 100-symbol burst/overhead или независимый review новой реализации. Предыдущий 474/1 full-suite result исторический; known stale minute fixture не исправлена.

## Семантика и ограничения

Исходный baseline evaluator/engine, правила, uniqueness, stale guards, FIFO/TTL/retry и Telegram text сохранены. **Но любая telemetry добавляет CPU/memory/event-loop работу**; отсутствие timing impact не доказано. Register проходит bounded retained records, hashing rules и bars; snapshot export копирует retained report. При высокой частоте/нагрузке latency может измениться. Требуется measurement и при необходимости уменьшение capacity/индексирование, не ослабление guards.

No live Bybit/Telegram/proxy/server startup/main/PR/merge/deploy/trading; секреты не извлекались. Age/reference/traversal не executable quote/fill/доходность. Не добавлены сигнальные фильтры. Старые Q1/Q2 механизмы намеренно НЕ исправлены: теперь они только наблюдаемы в пределах scope.

**До применения к рабочей установке:** fresh full offline suite с review известной stale fixture, independent review новых hooks/export/failure paths, bounded burst/overhead/retention, clean regenerate/apply final patch. `observation.patch` пока НЕ содержит v1 accounting: использовать его как полное новое обновление нельзя. Предыдущие README/patch handoffs не выдавать за validation этого слоя.

Ранний WIP checkpoint: `59cce5c66ab6713c0f47364f15b76b820d13c169`. Input server SHA256 `0ccc4d2123b6a2f93f6fed01650b9d57c6ef8a08b60115a6c1aa2049536c1dde`. Source ZIP SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Результаты/manifest рядом с тестами. Работа остановлена с резервом до original 380-credit threshold; новые широкие прогоны не начинать без нового решения.
