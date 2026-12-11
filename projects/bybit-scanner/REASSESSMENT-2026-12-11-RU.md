# Повторная проверка текущего состояния: качество сигналов

11.12.2026. Стартовая точка `7dcedc15717f23ba3eb889bd4a78d0b6cad1b828`, ветка `tasklet/event-semantics-latency-2026-12-11`. Это новый read-only аудит + документы, не изменение торговых правил, не deployment и не торговый результат.

## Первый checkpoint

Инвентаризация: исходный ZIP — 277 entries, 11 823 313 bytes; SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Canonical source = внутренняя папка `Bybit-Scanner-MANUAL-MTF` + `projects/bybit-scanner/implementation/` overlay, не исторические корневые server/engine.

Найдены обширные уже сохранённые аудиты правил, источников, signal quality и scheduler prefix coverage. Их выводы не выдаются за новые открытия. Важная актуализация: `ACCOUNTING-IMPLEMENTATION-STATUS-RU.md` новее `SIGNAL-QUALITY-HANDOFF`/`RESUME-HANDOFF`: bounded process-local Q1 actionability/Q2 prefix accounting **уже реализован**, но исходные notification/scheduling механизмы не изменены. Предлагать «впервые добавить учёт» как следующий этап неверно.

Текущая задача: сверить фактический overlay, выполнить свежую безопасную offline-проверку, выявить дельту/остаточные риски и составить единый приоритетный план. Исходные production-файлы, tests, patch, gates, очередь/TTL/notification policy не меняются. Сетевые Bybit/Telegram/proxy вызовы и старт scanner исключены. Текущий архив/overlay в изолированной папке не содержат перенесённых settings/data/private presets. Секреты не используются и не публикуются.

### Уже известное, не новая статистика

- Q1: исторический baseline trigger может быть отправлен после stop traversal; новый учёт только наблюдает это.
- Q2: latest-only scheduling + one-bar fresh-cross допускает пропуск qualifying prefix до вычисления либо до принятия результата; шесть прежних synthetic schedules это демонстрируют, но не устанавливают частоту в рынке.
- Q3: informational MTF enrichment и sync evidence work находятся перед отправкой в одном notifier; live p95/p99/overhead неизвестны.
- Q4/Q5: convention bar-open projection и causal right-wing pivot confirmation — кодовые факты, не автоматически ошибки/основание менять формулы.
- Нет авторски подтверждённых численных правил/независимых labels и executable-price данных. Precision/recall/PnL/quality lift неизвестны.
- Последний полный **исторический** suite: 474 / 1 failure до accounting v1. Accounting v1 отдельно имеет 8 pure + 7 scheduler tests; полный post-accounting suite/patch completeness ещё не подтверждены. Далее записывается только реально выполненная новая проверка.

## Завершённая дельта этого аудита

### 1. Новая проверка текущего overlay, не цитата старого отчёта

- **482 tests, 1 failure, 12.520с**: fresh полный unittest через сохранённый offline runner, external sockets/DNS запрещены, loopback разрешён для HTTP fixtures. Python 3.15.1, aiohttp 3.13.3; зависимости в отдельном venv. Единственный failure — `test_evidence_only_storage_failure_does_not_kill_notification`; других failures/errors нет. Это новый post-accounting результат, старые 474/1 и 457 OK не текущий статус. JS/browser/Windows/live не проверены.
- Повтор engine invariance против исходного ZIP: **PASS**, 1490 entry comparisons (150 positive), 864 setup comparisons, 680 full prefixes, 2 frozen-prefix checks. Synthetic, исходные поля/rejection reasons после исключения added evidence, не авторская/рыночная валидация.
- Повтор actual-method accounting scheduler harness: **7 tests OK**, 0.087с. Его AST extraction/mocks/минимальная SQLite не равны end-to-end Scanner или нагрузке; scope описан в исходном `ACCOUNTING-IMPLEMENTATION-STATUS-RU.md`. 8 pure accounting tests вошли в новые 482.
- Повтор test-only quality diagnostic: stale/valid minutes × evidence fault/no fault даёт прежние 4 результата; stop-traversed historical trigger вновь становится `sent` при mock Telegram. Ни одного реального send/fetch нет.

### 2. Почему red test не доказывает сломанный fallback, но не даёт «зелёный релиз»

`implementation/test_mtf_snapshot.py:156–162` переставляет clock на дальнюю шкалу MTF fixture, но оставляет minutes из `test_manual_candidates`. `:248–259` требует sent после injected evidence INSERT fault. Реальный minute age — 1 151 103 000мс вместо допустимых 90 000мс: guard отзывает candidate до enrichment/INSERT.

Повторный контроль на **текущем server**:

| minutes | INSERT fault | delivery | mock Telegram | capture |
|---|---|---|---:|---|
| исходные stale | нет | revoked | 0 | отсутствует |
| исходные stale | да | revoked | 0 | отсутствует |
| валидные только в diagnostic runner | нет | sent | 1 | stored_subject_to_retention |
| валидные только в diagnostic runner | да | sent | 1 | not_stored_observation_failure, 0 evidence rows |

Таким образом, **конкретный fail объяснён дефектом предпосылок теста**, и узкий fallback при валидных guards работает. Тест в нынешнем виде действительно не достигает intended injected fault и не страхует этот путь; это blind spot, а не основание объявить отсутствие всех регрессий. Диагностический runner проверяет capture, но для принятого test-only fix надо явно засвидетельствовать достижение fault. Нельзя просто поменять expected на revoked либо ослабить production guard. Общие DB/crash/commit/global-DB failure modes и operational timing остаются отдельно непроверенными. Код и tests в этом аудите не исправлялись.

### 3. Branch и ZIP — разные артефакты; patch тоже отстаёт

ZIP остаётся исходной поставкой, `implementation/` — overlay. `engine.py` отличается добавленной trigger evidence после исходных gates; новый differential PASS подтверждает исходные результаты в заданных synthetic cases, не абсолютную эквивалентность всех возможных входов. `manual_timeframes.py` заменяет вызов Telegram на observation wrapper. Server/UI и новые event_contract/mtf_snapshot/scan_observation обеспечивают event/evidence/latency/accounting слой. Новый manifest перечисляет SHA256 14 overlay files.

**Свежая проверка `observation.patch`: чисто применяется к исходному ZIP (exit 0), но НЕ воспроизводит текущий overlay.** Полученный server SHA256 `0ccc4d2123b6a2f93f6fed01650b9d57c6ef8a08b60115a6c1aa2049536c1dde`, текущий `e9034bdb4fc5027063207e9e416abb5e89b8972881bde3c9a990bd3b7636ca11`; в patch отсутствуют `scan_observation.py` и `test_scan_observation.py`. Остальные overlay файлы совпали с результатом patch. Это уже предупреждалось в accounting status; здесь проверено заново. Clean apply ≠ completeness/currentness. Patch не пересобирался, не использовать его как полную текущую поставку.

## Качество: три разные задачи и приоритет

| Задача | Что установлено | Что пока нельзя заключить |
|---|---|---|
| Инженерная надёжность | Latest-only/fresh-cross имеет воспроизводимые loss schedules; historical alert может прийти после stop traversal; enrichment стоит до отправки. Accounting v1 уже есть | Нет частоты missed/stale/delay в реальной нагрузке; process-local retained universe не все exchange closes. Не удалять stale-snapshot guard |
| Соответствие методике | Есть источниковая общая опора на Elliott/context/divergence/наклонную/liquidity/отмену; кодовые CCI/ATR/RR/anchors не подтверждены как универсальный алгоритм автора | Нельзя называть P3 confirmed, liquidity hit или baseline entry авторски подтверждённой сделкой. Новые TG passages не дают реализации |
| Прогнозная/торговая полезность | Entry — прошлый close, не executable fill; winner/loser не тождественен code bug | Нет независимых labels, fees/slippage/funding/quotes, поэтому precision/recall/PnL и ожидаемый lift неизвестны |

### P0 — узкое следующее действие, без новых фильтров

Отдельно согласовать **test-only repair** stale-minute fixture + fault-reached assertion, fresh full suite; затем пересобрать и clean-apply проверить полный overlay patch с manifest. Это исправляет проверяемость/поставку, не обещает торговое улучшение. До этого не deploy.

### P1 — маленький observational эксперимент на уже реализованном учёте

Не внедрять Q1/Q2 повторно. Сначала согласовать офлайн bounded burst/retention/failure-isolation test текущего accounting v1 на 100 symbols и затем, только при отдельном разрешении live shadow, собрать фиксированный период наблюдений (например 7 дней, срок — дизайн, не достаточная статистическая мощность). Ни autoorders, ни policy changes. Нужны:

1. Run/build/rules hashes; symbol list, stream generations, continuity/reset/repair events; scheduling/start/computed/accepted/discarded/guard/error outcomes и retention/eviction/error counters. Сохранять `/api/latency-export` **до restart**, поскольку учёт process-local. Привязка к каждому closed-bar identity; считать уникальные identities, не stage-attempt counters.
2. Полные causal completed 1м/15с inputs/availability на выбранных участках, либо заранее ограниченный raw capture; hashes и retained telemetry не восстанавливают отсутствующие prefixes. Исходные baseline events/evidence и все eligible/filtered/expired/failed/ACK subsets, не только sent.
3. Detection/enrichment/attempt/ACK times + observed post-trigger OHLC/actionability. Считать отдельно expected-observed/evaluated/accepted coverage и conditional latency p50/p95/p99, queue ages, stop/target traversed-at-attempt, unknown/evicted fraction. Не трактовать null как «цена не касалась» и ACK как human delivery.
4. Acceptance эксперимента: неизменные baseline/entry/SL/TP/guards/delivery policy на фиксированных replay fixtures; явный учёт saturation/unknown; измеренный overhead/peak memory/event-loop delay. Целевой порог latency/loss определить заранее, а не подогнать к результатам. Это исследует operational quality, не PnL.

Если обнаружен значимый coverage loss — отдельно сравнить bounded causal per-close **research replay** с latest-only, не отправляя догоняющие события как вход сейчас. Если преобладает stale-at-attempt — отдельно протестировать advisory label/notification policy. Если доминирует enrichment — budget/queue isolation experiment. Все три являются гипотезами до данных; доп. индикаторы не замена этому.

### P2 — fidelity и торговая проверка отдельно

Для fidelity: заранее выбранные positive/negative примеры с непрерывным графиком/аудио, anchors, wave degree, availability, trigger/отмена и независимой разметкой. Для predictive quality: chronological train/validation/untouched holdout, заранее зарегистрированная одна ablation, одинаковый event universe, executable bid/ask/fees/slippage/funding и правила fill/exit. Текущие 100 candidates не tuning/test benchmark. Не менять wing, line-time convention, CCI/ATR/RR/P3 по одному примеру или выигрышной истории.

## Источники и продолжение

Новый `AUTHOR-SOURCES-DELTA-2026-12-11.md` дополняет прежний digest: readable first-party-linked Telegram подтверждает употребление liquidity attraction/removal и stop caution. Это исторические контекстные тексты, не watch/audio transcript и не полный rulebook. Прежний источник сильнее по wave/MTF/divergence; его ограничения сохранены.

Сначала читать этот reassessment и `ACCOUNTING-IMPLEMENTATION-STATUS-RU.md`, затем прежние `SIGNAL-QUALITY-ANALYSIS`, `PREFIX-COVERAGE-AUDIT`, `RULES-AUDIT`, source digest, G1/G2 docs по необходимости. G1/G2 и observational accounting уже реализованы. Не повторять старые implementation proposals как новый план. Новые tests/logs/hashes — `results/reassessment-2026-12-11/manifest.json`.

Никаких production/test rule edits, main/PR/merge, deployment, scanner startup, proxy, live Bybit/Telegram, ордеров или новых secret artifacts в этой сессии. Продолжение требует отдельного решения о test-only repair/validation; бюджет не тратился до исчерпания.

### Точные current-code anchors (input commit)

- `implementation/engine.py:265–291` — последняя пара closed bars/fresh cross; `:310–337` — добавленная evidence; baseline numerical gates не переписаны.
- `implementation/server.py:1090–1134` — async snapshot/guard/invalidation/acceptance; `:1136–1162` — symbol-only очередь и один worker.
- `implementation/server.py:1297–1404` — enrichment/evidence path; `:1495–1555` — candidate-first notifier, TTL/P3, enrichment перед signal attempt; `:1551` — observational actionability hook, не rejection.
- `implementation/server.py:289–325` и `implementation/scan_observation.py:26–78,97–119` — bounded best-effort telemetry, first observed latest prefix и retained process-local export. Это не causal replay и не полный exchange denominator.
- `implementation/test_mtf_snapshot.py:157–162,248–259` — clock reset без обновления minutes и red fault-test assertions.

Воспроизведение: создать пустую изолированную папку из только top-level `.py/.html/.js/.cjs` ZIP + `research/p3-cases.json`, наложить 14 `implementation/` files с input commit, **не** settings/data/private presets; отдельный venv c aiohttp 3.13.3. Из этой папки `python run_offline_tests.py` (ожидается описанный red), `python verify_invariance.py /path/to/unmodified/ZIP/engine.py`; existing `results/accounting-2026-12-11/accounting_scheduler_tests.py SOURCE_DIR OUTPUT_JSON`; existing `results/signal-quality-2026-12-11/quality_diagnostics.py` с PYTHONPATH на изолированную папку. Входные hashes и новый environment записаны в manifest/results. Не запускать server/START/BAT.
