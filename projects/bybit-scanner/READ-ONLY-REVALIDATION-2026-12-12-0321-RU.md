# Сверка текущей версии: качество сигналов без изменения scanner

12.12.2026, отдельный read-only этап, начатый около 03:21 UTC. Это дополнение к `AUDIT-REPORT-2026-12-12-RU.md`, а не повторный выпуск scanner.

## Вывод для решения

**Новый доказанный торговый дефект не установлен. Не добавлять фильтры вслепую.** Самый полезный следующий эксперимент — измерить полноту обработки закрытых 15с префиксов одновременно с задержкой и стоимостью telemetry на текущем gate. Пока неизвестно, сколько подходящих событий реально теряется и какое влияние это имеет на торговый результат.

**Ветка — не готовая подтверждённая установка.** Она содержит исходный ZIP, отдельный `implementation/` overlay, canonical patch и материалы воспроизведения. Нынешний patch воспроизводит выбранное дерево source/test assets; это проверено ниже. Но ни старый ZIP, ни исторические корневые `server.py`/`engine.py` не стали новой интегрированной сборкой от наличия overlay. Устанавливать только папку implementation или запускать корневой server как «актуальный scanner» неверно. Полная Windows/install/migration/rollback/live готовность не проверялась. Одновременно неверно говорить, что в ветке «только документы»: изменения реализации там уже существуют с прежних этапов.

## 1. Точная база и свежие доказательства

- Зафиксирован HEAD `5c0712bd13412abe08aed292a39e72c8e567ea43` ветки `tasklet/event-semantics-latency-2026-12-11`. По истории это docs-only commit; прежний handoff относит runtime к `795e9767f311a5ae885442c61347bffbc69d0cab`. Последнее — ссылка на сохранённую историю, а не свежая проверка всех файлов между commits.
- ZIP `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`: 11 823 313 bytes, 277 entries, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Внутренняя папка `Bybit-Scanner-MANUAL-MTF`.
- Через GitHub прочитаны последние audit/handoff, reconciliation, signal-quality analysis, source matrix и project context. Затем скачаны 17 файлов `projects/bybit-scanner/implementation/`; статически просмотрены ключевые пути engine, server, stale_delivery, scan_observation и оригинальные engine/mtf_liquidity. Все скачанные Python overlay-файлы разобраны AST без imports/исполнения.
- Fresh data-only сборка: выбраны 68 исходных top-level `.py/.html/.js/.cjs` и `research/p3-cases.json`; применён canonical `observation.patch` с `--batch --fuzz=0 -p1`. Exit0, **78/78 итоговых assets побайтово совпали** с эталоном ZIP+17 overlay; missing/extra/mismatch отсутствуют. Patch SHA256 `61ad653ad982b18da3f9bad570a5ed6fa5d7afc40be0ac280da715762f51bdcf`.
- Это не сравнение всего ZIP/установки. Settings/data/private presets/binaries не входят в equality. `prepare_worktree.py` прочитан, но не запускался; он извлекает полный ZIP и копирует overlay, поэтому перенос пользовательских данных/настроек требует отдельной осторожности.
- **В этой итерации suites не запускались.** 19 focused / 501 full OK и прежние invariance результаты — исторические результаты предыдущего audit, а не свежие результаты настоящей сверки. AST и equality не доказывают runtime correctness.

Сырые результаты текущей проверки: [manifest](results/read-only-revalidation-2026-12-12-0321/manifest.json), [patch log](results/read-only-revalidation-2026-12-12-0321/patch-apply.log), [source check](results/read-only-revalidation-2026-12-12-0321/source-check.json). Исходный код не изменён и не исполнялся; server/START/BAT, live Bybit/Telegram/proxy и торговля не запускались.

## 2. Что действительно остаётся нерешённым

Все `I/` ссылки ниже означают `projects/bybit-scanner/implementation/` на зафиксированном HEAD. Для сравнения original ZIP указано явно. Это **сверка статуса прежних выводов**, не выдача их за новые открытия.

### Приоритет 1 — полнота detector, не только скорость доставленных alerts

`I/engine.py:265–291` требует fresh cross последней пары closed bars. `I/server.py:1153–1169` хранит в очереди symbol с coalescing, не каждое immutable закрытие; `:1130–1148` отбрасывает вычисление устаревшего snapshot и назначает новый проход. Таким образом, событие, существовавшее только на промежуточном prefix, может не попасть в accepted result. Это механизм кода, **не измеренная частота реальных потерь**. Snapshot guards полезны; их нельзя удалять ради красивой latency.

`I/scan_observation.py:32–69,106–117` уже ведёт учёт, но process-local bounded denominator не равен полной истории биржевых closes. Нельзя считать первый наблюдённый latest prefix доказательством отсутствия более ранних пропусков, а низкий p95 только отправленных событий — доказательством полноты.

**Действие:** следующий bounded эксперимент из раздела4. Per-close replay сначала только reference для исследования; не отправлять пропущенные исторические entries как текущие сделки.

### Приоритет 1 — критический путь до попытки отправки

`I/server.py:1552–1579` сначала ждёт manual candidate path, затем baseline enrichment; `:1610–1623` выполняет final gate, durable claim/attempt snapshot, optional diagnostics и transport wrapper. Это оставляет несколько источников времени между trigger и transport. Наличие final gate не делает их бесплатными, а слово «no await» не означает нулевую CPU/SQLite/serialization задержку до сетевой записи.

**Не доказано:** какой участок является bottleneck в реальном запуске. Нужны отдельные timestamps и coverage на одинаковом workload, а не предположение по размеру кода. Приоритеты/изоляцию enrichment/telemetry менять только после измерения; порядок, TTL и guards сейчас не менять.

### Уже адресовано — stale stop/target из original ZIP

Не предлагать «добавить gate» заново. `I/stale_delivery.py:24–68` проверяет frozen payload, наблюдённые post-trigger stop/target касания, gaps/duplicates/возраст и unknown; `I/server.py:1512–1544` сохраняет terminal decision, `:1577–1618` ставит pre/final gate и conditional claim. Trigger bar до своего close не используется как последующее движение.

Ограничение остаётся договорным: OBSERVED_PREFIX не знает ненаблюдённый хвост и не гарантирует цену исполнения/состояние непосредственно при network write. Entry — прошлый close (`I/engine.py:307–312`), ACK — не прочтение/исполнение. Это не новый дефект и не повод без решения пользователя заменять режим на STRICT_COVERAGE. Полный crash/ACK/DB/race proof настоящей статической проверкой не получен.

### Приоритет 2 — source fidelity, а не выдуманные «авторские» числа

`I/engine.py:12–31,269–306` содержит CCI20, pivots2, 7м/15с, ATR buffers, local-five, одну выбранную crossing line и minRR1.5. Это экспериментальная формализация. Точная степень/вложенность/опоры, обязательность ретеста, момент подтверждения и правила выхода должны быть размечены причинно. `mtf_liquidity.py:133–179` исходного ZIP описывает информационную OHLC-аннотацию 1ч/4ч, а не footprint/orderflow и не обязательный входной фильтр. Наличие MTF-аннотации не подтверждает соответствие показанным кластерам по ценовым уровням.

## 3. Что заново удалось получить у первоисточника

Свежий web extraction `https://www.youtube.com/watch?v=3ST1jeb3tI4` вернул uploader `@igor_kripta`, дату 26.01.2026, описание и **раздел Transcript на английском** без временных меток. Не установлено, является ли это оригинальной дорожкой, ASR или переводом. Аудио/график не проверялись. Это улучшение текстовой доступности относительно прежнего ограниченного extraction, но не полная авторская верификация.

Сохранённый в ветке `results/bounded-accounting-2026-12-11/youtube-3ST1jeb3tI4-transcript.txt` — отдельный русский displayed transcript с временными метками и собственным предупреждением «not audio/visual verified». Это первичный текстовый extract по заявленному provenance, не моя новая проверка его браузерного получения. Прежняя `YOUTUBE-SOURCE-CODE-MATRIX-RU.md` — аналитическая интерпретация, а не сам transcript.

Оба текста качественно согласуются: пример 5м/1м, локальные пять субволн внутри старшей пятой, локальная/старшая наклонные, ретест в показанном сценарии, выход в районе волнового/ликвидностного контекста, кластеры и пауза после завершения сетапа. Например, прежние timestamps 0:10–1:25 и 1:45–2:16 можно использовать как **кандидаты для будущей audiovisual разметки**, не как проверенные координаты scanner.

Свежая страница `https://www.youtube.com/watch?v=fqloAOmIIVk` одновременно содержит error marker и читаемые metadata: название 30с+7м, описание RSI/дивергенции/волны. Она не доказывает, что 15с scanner ошибочны или что RSI автоматически лучше CCI. Один пример 5м/1м также не устанавливает универсальные таймфреймы.

**Практический вывод:** качественная опора на волны/наклонные/контекст есть; точные универсальные CCI20/ATR/RR/MTF/P3 правила не установлены. Не переносить численные примеры, «почти гарантировано» или заявленный профит автора в статистику эффективности. Полные чужие transcripts в этот checkpoint не перепубликуются; сохранены provenance, hashes и краткое резюме.

## 4. Один конкретный следующий эксперимент — preregistration до запуска

**Цель:** различить detector coverage loss и conditional latency, не менять eligibility и не тестировать доходность на synthetic данных. Требует отдельного согласования исполнения harness; сейчас это спецификация, а не выполненный benchmark.

1. **Зафиксировать** code/rules hashes, seed, окружение и workload до измерения. Текущий OBSERVED_PREFIX, очередь, TTL90с, guards, mock transport и DB policy одинаковы во всех arms. Никакой внешней сети.
2. **Независимый universe:** generator создаёт immutable закрытия `(run,symbol,bar_close,generation,rules_hash)` до scheduler. На каждом causal prefix вычисляется reference outcome без будущих pivots/ATR/зон. Все закрытия, а не только queued/observed rows, попадают во внешний append-only журнал. Для timing-only runs можно использовать фиксированный compute workload, но его нельзя выдавать за benchmark настоящего detector.
3. **Матрица нагрузки:** 1/25/100 symbols; распределённые и синхронные закрытия15с; одинаковые frozen sequences; baseline, telemetry ON/OFF. По 3 повторения в чередующемся порядке после одинакового warm-up; duration зафиксировать до запуска и длиннее хотя бы двух оборотов capacity4096 при100×15с. Retention/restart/churn — отдельные явно помеченные сценарии, не смешивать с steady state.
4. **Журнал каждого close:** generated/available, scheduled, start, computed, accepted-current либо superseded/discarded/guard/error, signal UID, gate decision, attempt invocation, mock ACK/unknown; монотонные времена для длительностей и UTC для привязки. Неполные события right-censored/unknown, не «успех за0мс». Потерю telemetry и eviction считать отдельно; независимый denominator не должен исчезать вместе с ними.
5. **Сравнения:** доля всех prefixes, реально accepted-current; recall qualifying reference events с единым causal universe; p50/p95/p99/max для available→accepted и trigger→attempt/ACK; очередь и event-loop lag; CPU/memory/SQLite/enrichment overhead; expiry/held/revoked/unknown отдельно. Совместно показывать latency и coverage, чтобы быстрый subset не скрывал пропуски. Mock ACK не человек и не рынок.
6. **Acceptance-инварианты:** ON/OFF не меняет reference detection/formulas и safety decisions при одном input/clock; нет duplicate UID/повторной попытки после unknown; каждый generated close имеет terminal classification или явный unresolved. Порог допустимого loss/latency и минимального полезного эффекта задаёт пользователь до результатов; универсальные SLA не придумывать.
7. **Правило решения:** сначала установить величину/причину. Только после этого отдельно согласовать одну архитектурную ablation (например, bounded per-close research evaluation или изоляцию enrichment). Изменение доставки не должно превращать historical catch-up в совет войти сейчас.

## 5. Проверка собственно торгового качества после инженерного этапа

Нужны независимые positive/negative/ambiguous author labels с двумя разметчиками, symbol/date/exchange/TF/anchors/availability и сценариями отмены/SL/TP. Не размечать только красивые прибыльные ролики. Отделить manual candidate, baseline trigger, sent и executable trade.

Далее — chronological development/validation/untouched holdout, purge/embargo по пересекающимся outcome horizons, заранее одна ablation и фиксированный universe инструментов на тот момент (включая delisted/outages). Не настраивать правила на прежних100 candidates или на holdout. Replay только данных, доступных к соответствующему времени; right-wing pivot становится известен после закрытия подтверждающей свечи.

Торговая entry model — доступная после latency bid/ask/fill, не исторический close. Учесть spread, fees, slippage, funding и ликвидность; при двух касаниях в одной OHLC без tick path оставить порядок ambiguous. Публиковать gross/net expectancy, MAE/MFE, drawdown и uncertainty с кластеризацией symbol/day/setup; сообщать число независимых setups. До таких данных нельзя обещать рост precision/recall/PnL от любого нового фильтра.

## Статус checkpoint

Только новые документы/evidence. Existing docs, production/tests/patch/settings/данные и остальные файлы ветки сохранены без изменения. Публикация этого checkpoint — отдельный docs-only commit после approval. Этот отчёт не разрешает реализацию нового эксперимента, deploy или live shadow.
