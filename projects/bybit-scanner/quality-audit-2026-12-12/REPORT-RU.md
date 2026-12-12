# Bounded аудит качества сигналов: что подтверждено и чего ещё нет

Дата: 12.12.2026. Проверенный HEAD: `7682f7b21f45b5528e104a85891d98e9ef0aa94d`, ветка `tasklet/event-semantics-latency-2026-12-11`. Это аудит, не изменение стратегии и не разрешение на live-запуск. Runtime-файлы не изменялись; main не изменялся.

Pinned источники: [commit](https://github.com/Vladimir7193/P4/commit/7682f7b21f45b5528e104a85891d98e9ef0aa94d), [последний checkpoint](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/session-2026-12-12-resume/CHECKPOINT-RU.md), [FINAL-MANIFEST](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/session-2026-12-12-resume/FINAL-MANIFEST.json).

Код findings: [admission identity/policy L20–40](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/implementation/scan_admission.py#L20-L40), [observation binding L333–341](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/implementation/server.py#L333-L341), [async admission guard L1208–1233](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/implementation/server.py#L1208-L1233), [maintenance L1364–1380](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/implementation/server.py#L1364-L1380), [test L199–208](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/implementation/test_server.py#L199-L208), [telemetry limitations L106–117](https://github.com/Vladimir7193/P4/blob/7682f7b21f45b5528e104a85891d98e9ef0aa94d/projects/bybit-scanner/implementation/scan_observation.py#L106-L117). Git blob hashes исходных файлов findings совпали с проверенным ZIP; ссылки не указывают на старый root runtime.

## 1. Восстановленный актуальный контекст

Прочитаны последние `session-2026-12-12-resume/CHECKPOINT-RU.md` и `FINAL-MANIFEST.json`, а не старый CONTINUATION-MANIFEST. Исследовался **ZIP-кандидат внутри этой папки**, не старый `server.py` в корне репозитория. Ниже line refs относятся к файлам внутри ZIP; соответствующий исходник лежит в `projects/bybit-scanner/implementation/` на проверенном HEAD.

Подтверждены:
- кандидат 294114 байт, SHA256 `aba4bf9d8f3498e10ca18ffa27ab7062b2e17419eda8cf0ef347b5631a04fe4c`;
- исходный `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`;
- все **67** runtime/test hashes из FINAL-MANIFEST совпали с распакованным кандидатом;
- повторная canonical invariance: PASS, 1490 entry comparisons / 150 positive, 864 setup comparisons, 680 full-prefix comparisons, 2 frozen-prefix checks. Сравнение исходных полей после удаления добавленного trigger_evidence. Это synthetic equality engine на выбранных входах, **не** equality полного Scanner, его coverage или исполнения сделок.

Evidence: `evidence/artifact-verification.json`, `evidence/invariance.json`.

## 2. Тесты: результат с оговоркой, а не безусловные 535 deterministic

Окружение: Python 3.15.1, aiohttp 3.14.5. В исходном окружении aiohttp отсутствовал; первичная попытка дала import errors и не считается проверкой кандидата. После отдельной установки зависимости:
- первый полный запуск: **535 tests, 1 failure**, остальные 534 успешны;
- изолированный повтор `test_server.py`: **32/32 OK**;
- повтор полного suite: **535/535 OK**.

Первое падение: `test_server.ScannerTests.test_maintenance_repairs_fresh_tail_with_pending_gap`, `test_server.py:199–208`, ожидал один `warm`, получил ноль. Код `server.py:1364–1380` начинает с `last_repair=0`, затем требует `time.monotonic()-last_repair > 60`. Test не фиксирует monotonic clock. Дополнительный детерминированный probe на настоящем Scanner (mock только внешних операций и часов): при monotonic=30s первая итерация вызывает warm 0 раз; при61s —1раз. Это объясняет зависимость первого запуска от cold monotonic domain. Первый полный запуск не записывал monotonic, поэтому точную причину именно той попытки нельзя доказать задним числом; воспроизведён достаточный механизм, совместимый с failure.

Следствие: не заявлять независимую гарантию «535 всегда детерминированно проходят». Наблюдается clock-sensitive test/initial repair cadence. При monotonically small domain первая repair-проверка откладывается до порога; это **не доказательство пропущенной рыночной сделки**, не доказательство систематического отказа WS/recovery. Исправление теста/инициализации отдельно согласовать; в этом аудите код не менялся.

Evidence: `evidence/suite.log` (failure), `server-repeat.log`, `suite-repeat.log` (pass), `accounting-probe.json` (контролируемые часы).

## 3. Подтверждённые измерительные ограничения

### M1. Superseded counter не равен потерянным уникальным prefix/entry

`scan_admission.py:20–26` включает `decision_mono_ns` в identity. `server.py:1069–1078,1270–1278` получает новый D при каждом capture. Два подряд `queue_symbol('X')` при совершенно одинаковых raw minutes/seconds/rules создали разные identities и вернули `admitted`, затем `superseded_pending`, а не duplicate. В probe нет нового рыночного prefix.

`scan_admission.py:32–40` корректно реализует bounded replacement как policy; finding относится к **интерпретации счётчика**, а не к доказанной потере сигнала. Суммировать superseded как «missed trades» нельзя. Нужны раздельные request/attempt ID, stable input revision/prefix ID и связь replacement old→new. D остаётся частью causal decision evidence; не предлагается просто удалить D и ослабить контракт.

### M2. Telemetry start может относиться не к ticket, который реально обрабатывают

`server.py:1208–1233` вызывает `scan_observe('start', symbol)` до проверки admission. `server.py:333–341` регистрирует **текущий cache**, а не `admission.context`. `scan_observation.py:32–69` выбирает latest closed prefix и помечает старые scheduled как superseded.

Repro: принят ticket с trigger close45000000; cache получил следующий15s bar; start старого ticket записан у close45015000. Старый prefix имеет outcome `superseded_before_start`, новый —`guard_blocked`; `instrumentation_errors=0`. Реальная проверка `entry_context_current` безопасно отклонила старый ticket, **signals=0**. Это не unsafe entry, а неверная атрибуция попытки/guard к identity. На таких строках нельзя строить точные per-ticket latency/queue-loss denominators.

Нужно привязывать start/result к принятому ticket/prefix и отдельно фиксировать состояние нового cache; сохранять конкретный unknown/guard reason. Сейчас temporal exceptions с разными причинами схлопываются в общий telemetry guard_blocked (`server.py:1231–1233`); текст причины в mutable symbol diagnostics не заменяет ledger каждой попытки.

### M3. Имеющаяся telemetry не является записанным потоком

`scan_observation.py:106–117` честно сообщает bounded process-local/not persisted, observation-start universe, attempts вместо unique denominators, restart/eviction limitations. Raw input replay не сохраняется. Следовательно, её экспорт не восстанавливает все availability revisions, несделанные вычисления, все exchange closes или независимую разметку.

Существующий `session-2026-12-12-paired/paired_offline.py:1–4` сам определяет scope как synthetic snapshot injection без ingress/finalizer. Его два arm — разные horizons в одном выбранном source profile, а archive/overlay запускаются отдельно. Это полезный boundary witness, но не paired baseline-vs-current на одной реальной записи с queue/availability ledger. Он не является готовым replay для нового Contract A: direct cache injection не материализует его provenance. В этом аудите старый harness не запускался и не объявляется regression текущего runtime.

Evidence M1–M2: `probe_accounting.py`, `evidence/accounting-probe.json`. Все probes synthetic; detector не stubbed. Нет утверждения о частоте этих случаев на реальном рынке.

## 4. Что пока нельзя вычислить честно

Нет предоставленной этому аудиту immutable real-stream recording с receive/materialization clocks, конфигурацией и universe, полной per-close expected ledger и независимыми setup/anchor/entry labels. Поэтому значения **precision, рыночные misses/recall, реальная latency distribution, queue-loss rate, unknown rate и net profitability сейчас неизвестны**, а не равны нулю.

Зелёные functional tests не дают throughput/endurance SLA. Superseded requests не тождественны missed reference opportunities. Code-reference opportunities не тождественны правильным входам по независимой разметке. Close-trigger price не executable fill. Уменьшение числа уведомлений не доказывает улучшение precision.

RSI/retest/новые RR thresholds не добавлялись. Fidelity стратегии Игорю Андрееву (@igor_kripta) в этом аудите **не проверялась**: не использован непроверенный пересказ его правил, независимой source-to-code карты нет. O1/O2 notifier faults остаются отдельно известными ограничениями из актуального checkpoint; здесь заново не проверялись.

## 5. Один следующий минимальный эксперимент

**Ticket-aware replay/accounting conformance на одной неизменной записи**, без новых фильтров и без торговли. Сначала измерительная пригодность, затем сравнение качества. Подробная preregistration и схема — `NEXT-EXPERIMENT-RU.md`.

Минимальная единица: один заранее выбранный liquid symbol, 30минут оценочного окна плюс отдельный warmup, исходный ZIP и точный candidate, одни settings/rules и один ordered availability ledger. Это проверка harness, не статистическое доказательство качества. Если записи нет, следующий шаг требует предоставить/отдельно разрешить её read-only сбор; текущий аудит не подключался к exchange, Telegram, proxy и не запускал server.start. Свежие исторические OHLC не заменяют recording.

Gate до интерпретации результатов: одинаковый hash входа обоих arms; stable prefix↔ticket↔attempt linkage; неизвестные/потери явно учтены; повторный replay совпадает; adversarial M1/M2 fixtures корректно классифицированы. Не прошёл gate — публиковать только instrumentation failure, не precision/recall improvement. После gate независимая blinded разметка и chronological holdout с fees/spread/slippage/funding — отдельная стадия, один фильтр за раз.

## 6. Воспроизведение

Распаковать candidate и original ZIP с указанного HEAD в отдельные каталоги. Использовать Python3.15.1; установка зависимостей — отдельная операция до offline tests:

```sh
python -m pip install 'aiohttp==3.14.5'
cd /absolute/candidate/Bybit-Scanner-A-QUEUE-CANDIDATE
python run_offline_tests.py > full.log 2>&1
python run_offline_tests.py test_server.py > server.log 2>&1
python verify_invariance.py /absolute/original/Bybit-Scanner-MANUAL-MTF/engine.py > invariance.json
python /absolute/audit/probe_accounting.py --candidate "$PWD" --output accounting-probe.json
```

Network guard suite допускает loopback local HTTP и запрещает Python socket external connect/DNS (`run_offline_tests.py:11–32`); это не OS sandbox. Probe запрещает socket connect/DNS. Установка dependency отдельно использовала package network. Никакого live market data/endurance, Windows install/migration/rollback, browser UI, notifier fault rerun, исполнений или PnL в рамках аудита не было.
