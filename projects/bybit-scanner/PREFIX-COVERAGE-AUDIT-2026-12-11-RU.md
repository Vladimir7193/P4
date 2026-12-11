# Fresh-cross и latest-only scheduler: узкая проверка Q2

11.12.2026. Входной commit `31f7a9ca7a689a7368a1c7c8ec673622998c4d5c`. **Только offline diagnostics/документы; scanner/его production tests/правила не изменены. Не выпуск и не торговая статистика.**

## Что добавлено к прежнему аудиту

`SIGNAL-QUALITY-ANALYSIS-2026-12-11-RU.md` уже показал, что entry на prefix N исчезает на N+1, но явно оставил полный scheduler race непроверенным. Здесь этот gap сужен: **реальные методы очереди, async snapshot invalidation и записи baseline** проходят детерминированные расписания обновления. Это не новая стратегия и не повторное обнаружение прежнего Q2.

Новый прогон: **6 tests OK**, Python 3.15.1, 0.090с. Actual outputs/hashes: `results/prefix-coverage-2026-12-11/results.json`, `tests.log`; runner рядом. Время прогона — не latency/throughput benchmark.

## Метод и границы достоверности

Из `implementation/server.py` через Python AST без изменения тел/декораторов извлечены `evaluate`, `calculate_snapshot`, `evaluate_async`, `queue_symbol`, `scan_worker`. В runner записаны hash всего source и AST каждого метода. Использованы реальные `engine.entry_15s`, закрытые synthetic bars штатного `test_engine.entry_fixture`, asyncio queue/worker и SQLite `INSERT OR IGNORE` с тем же UNIQUE(symbol,setup_id).

**Заменены:** поиск старшего setup фиксированным synthetic fixture, clock/synchronization, manual candidate/observation freeze/log sinks и минимальная инициализация Scanner. Сам `server` не импортируется/не стартует. Настоящий `asyncio.to_thread` выполняет расчёт; event barriers только контролируют, в какой момент готовый результат возвращается worker. Нет искусственного sleep, заявляемого как реальное время расчёта. Сеть запрещена до imports. SQLite только `:memory:`.

Поэтому это scheduler/entry unit integration, **не end-to-end запуск Scanner**, не proof фактической перегрузки, не тест setup discovery/evidence persistence/100-pair workload. Минимальная SQLite schema повторяет необходимые поля/unique constraint, но не проверяет все production triggers/migrations. Synthetic direction в новом runner — LONG; отдельный SHORT scheduler replay не выполнен. Прежний полный suite и известный red fixture здесь не исправлялись/не повторялись.

Независимое read-only review runner, sources и outputs не выявило существенной ошибки harness; reviewer тесты не перезапускал. Оно подтвердило узкую формулировку: qualifying prefix может быть пропущен **до расчёта либо до сохранения результата**. In-flight positive действительно вычисляется, поэтому фраза «в этих сценариях entry никогда не рассчитывается» была бы неверна. Summary review сохранён рядом с результатами.

## Наблюдения

В fixture prefix N заканчивается bar-open 885000мс, trigger-close 900000мс; N+1 — bar-open 900000мс. Это условная шкала fixture, не биржевой timestamp.

| Расписание | Реально вычислено | Baseline rows | Смысл |
|---|---|---:|---|
| Контроль: N обработан до обновления | N: positive | 1 | Настоящий entry проходит в SQLite |
| N поставлен в очередь; до старта worker приходит N+1 | Только N+1: no cross | 0 | Coalescing хранит symbol, а не identity каждого close; N не вычисляется |
| N уже вычислен positive в thread; до возврата результата приходит N+1 | N: positive → discard; N+1: no cross | 0 | Snapshot guard правильно запрещает старую запись, но fresh-cross не восстанавливается |
| Во время расчёта изменяется только minute input; bars15 остаются N | N: positive → discard; N повторно: positive | 1 | Не любое invalidation теряет trigger: при том же prefix повтор может восстановить его |
| Один и тот же N вычислен дважды | N: positive дважды | 1 | UNIQUE(symbol,setup_id) не даёт дубликата baseline |
| Во время расчёта min_rr меняется на 1000 | N: positive → discard; N с новыми rules: negative | 0 | Guard rule changes полезен; нельзя просто удалить проверку stale snapshots |

Во всех сценариях очередь опустела; runtime error не возник. Пустая очередь и живой worker **не доказывают полноту покрытия закрытий**. Здесь не утверждается, что текущий UI обещает такую полноту.

## Где находится причина

- `implementation/engine.py:265–291`: fresh-cross только на последней паре закрытых bars, не проверка всех необработанных закрытий.
- `implementation/server.py:1054–1077`: snapshot снимается из текущих списков; любое изменение minutes/seconds/rules/boundary отклоняет результат и ставит symbol снова.
- `server.py:1081–1104`: queued identity — только symbol; intermediate prefix не сохранён как самостоятельная работа.
- `server.py:990–1006`: journal/evidence baseline появляется только после положительного принятого результата; вычисленный, но отвергнутый positive не становится baseline event.

Это конфликт **latest-state scheduler и edge-trigger detector**. Сам stale-snapshot guard не ошибка: он защищает от reconnect/repair/rule races. Нельзя чинить потери удалением этого guard или отправкой исторического сигнала как актуального входа.

## Дополнительный измерительный blind spot

`server.py:288–323` строит `baseline_bar_close_to_detection` только по уже записанным baseline events с известными times. Ни невыполненный N, ни отвергнутый до записи N не входят в эту percentile выборку. Поэтому низкий p95 записанных событий **совместим** с потерей event coverage; это условная метрика, не end-to-end recall и не доказательство отсутствия задержек. Никакой новый реальный p95 здесь не вычислялся.

Это расширяет прежний Q2 measurement plan: сравнивать latency без coverage нельзя. Пропущенный prefix также не равен пропущенному истинному торговому сигналу: наличие entry на нём устанавливается только causal offline replay.

## Самое узкое следующее улучшение — сначала измерение

Отдельно согласовать observational patch, который **не меняет** baseline, gates, order, TTL, retries и сетевые запросы:

1. Ввести identity ожидания `(run_id, symbol, stream_generation, rules_hash, bar_close_at)` для каждого закрытого, continuity-verified 15с prefix после текущей границы. Setup пока может отсутствовать: это нормальный evaluated-negative, а не skipped.
2. Учитывать `scheduled`, `started`, `computed`, `accepted_current`, `superseded_before_start`, `discarded_after_compute`, `guard_blocked`, `error`. `computed` не terminal: для каждой identity должен быть явно определён terminal outcome или `pending`. Повтор того же prefix — отдельная attempt, а не новая expected identity.
3. У invalidation хранить **причины раздельно**: newer_seconds/minute_update/rules_change/stream_generation/symbol_removed; причины могут сочетаться. Не записывать hidden positive как production entry; counters/research diagnostic отдельно.
4. Считать `expected`, `evaluated`, `not_evaluated`, `pending`, guard states и age distributions. Coverage = evaluated identities / expected identities с явно заданными guards, не «записанные сигналы / bars». Проверять множество identities, не только совпадение сумм counters.
5. Bounded buffer/export/retention, измерить overhead. Не писать полный market snapshot при каждом close без оценки памяти/SQLite/event-loop цены. Для ground-truth replay нужны causal входы, а не один hash; hash сам по себе потерянные inputs не восстановит.

Acceptance observational patch: все 6 расписаний сохраняют прежние baseline rows/entry/SL/TP/P3/delivery; accounting различает queued miss и in-flight discard; repeated/minute-only retries не удваивают expected; reconnect/repair не смешивает поколения; bounded burst не теряет telemetry молча; saturation имеет explicit dropped/unknown count. Полный offline suite/invariance и overhead/load — отдельные обязательные проверки реализации, сейчас не выполнены.

## Если измерения подтвердят проблему

Следующая отдельная гипотеза — bounded per-close **causal research replay**, параллельно latest-only baseline. Для каждого исторического close брать лишь доступные тогда completed minute/15s prefixes, anchors/confirmation, generation, rules, continuity proofs. Поздний repair не подменять знанием «тогда было известно». Unknown availability оставлять unknown. Пропуски retention/budget фиксировать явно.

Late research event не должен автоматически попадать в live Telegram/трактоваться как «войти сейчас». Сначала сравнить missed positive prefixes, compute cost и detection delay на заранее фиксированной выборке. Только после этого обсуждать изменение production scheduling/notification policy. Не ослаблять свежесть/continuity и не добавлять индикаторы как замену исправлению наблюдаемости.

## Воспроизведение без secrets/server startup

1. Скачать исходный ZIP и файлы `implementation/engine.py`, `implementation/server.py` с input commit выше. Проверить ZIP SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`.
2. Создать пустую временную директорию. Из ZIP скопировать **только** `divergence.py`, `p3_assessment.py`, `test_engine.py`; добавить engine/server из overlay. Не извлекать data/settings/private presets. Сверить module SHA256 с `results.json`.
3. Выполнить `python prefix_scheduler_diagnostics.py /absolute/source-dir /absolute/results.json`. Требуется Python со stdlib asyncio/sqlite; aiohttp не нужен, server не импортируется.
4. Ожидается 6 tests OK и JSON с двумя сценариями baseline loss при контролируемом N→N+1. Это доказательство возможности механизма, **не частоты в рабочем запуске**.

## Практический приоритет

Сначала устранить неверную трактовку качества: baseline trigger ≠ авторская сделка ≠ fill; latency captured-events ≠ coverage. Затем test-only исправить известную stale minute fixture (прежний аудит), согласовать observational Q1 actionability + Q2 coverage/Q3 budget. Точные авторские line/degree/CCI/ATR правила остаются unknown по прежним источникам; новый просмотр канала здесь не выполнялся. Никаких подтверждённых precision/recall/доходности или обещания quality lift.
