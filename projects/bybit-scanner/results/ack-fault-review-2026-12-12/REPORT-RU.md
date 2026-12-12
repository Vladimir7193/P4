# ACK / SQLite fault review — новый ограниченный результат

12.12.2026, этап после HEAD `4705add285f2a096a650cf00085e1aa3582146f4`. Ветка: `tasklet/event-semantics-latency-2026-12-11`. Только исследовательские tests/docs/evidence; production, patch, rules, guards, TTL и настройки не изменялись.

## Решение в двух предложениях

**До новых торговых фильтров стоит закрыть два воспроизводимых пробела надёжности доставки:** необработанный SQLite fault после transport result завершает единственную notifier task; отображение ACK может игнорировать уже сохранённый успешный `delivery_attempts` outcome. Это относится к доступности уведомлений и достоверности их статуса, **не к предсказательной силе/доходности стратегии**. Исправление в этой итерации не выполнялось.

## Что не повторяли

Прочитаны актуальные audit/handoff, read-only revalidation, YouTube/source matrix и validation plan. Ветка уже содержит OBSERVED_PREFIX gate, исправленную упаковку и прежние 19 focused / 501 full OK; это **исторические результаты**, здесь suites заново не запускались. Полный аудит, latency benchmark и strategy tuning не повторялись.

Для новых тестов собраны 60 top-level Python assets original ZIP + текущего overlay, без settings/data/private presets и без запуска приложения. Точный вход, среда и hashes — `manifest.json`. Внешние transport вызовы заменены `AsyncMock`; existing runner блокирует Python non-loopback connect/DNS (не OS sandbox). Установка aiohttp была отдельной подготовкой среды, не сетевой работой scanner. Не использовались server.start/START/BAT, Bybit, Telegram, proxy, live shadow или торговля.

## Свежие результаты: 6 characterization cases OK

`test_ack_fault_review.py` — **характеризация нынешнего поведения**, а не зелёные acceptance tests исправленной системы. Пройденный тест может намеренно подтверждать дефект. Время 0.105с не latency scanner/SLA.

| Case | Наблюдаемое поведение неизменённого кода |
|---|---|
| 01. Failure записи attempt outcome после mock ACK | notifier task завершилась исключением; первый signal `sending`, outcome NULL, второй signal остался `pending`. Optional ACK journal сохранил `accepted`; после restart первый стал `unknown`, accepted evidence сохранилось |
| 02. Failure final signal status после сохранения outcome | notifier завершилась; первый `sending`, durable outcome `sent`, второй `pending`; при наличии optional journal projection показывает `accepted` |
| 03. Тот же final-state fault, optional observation no-op | durable outcome **`sent`**, но records() показывает **`api_acceptance=unknown`**. После restart: lifecycle `unknown`, durable outcome всё ещё `sent`, projection всё ещё unknown |
| 04. Outcome fault + отсутствующий optional ACK journal | после restart `unknown`, durable ACK отсутствует; не выдуман успех. Это корректная неопределённость, не повод автоматически повторять |
| 05. Cancellation во время mock request | `sending` + outcome NULL → после restart `unknown`, не `pending`. Защита от автоматического повтора в этом сценарии сохранена |
| 06. Контроль: observation no-op без DB fault | `sent`, durable outcome `sent`, projection accepted через legacy delivery state. Само отсутствие optional journal чистую отправку не ломает |

Сырые snapshots — `ack-fault-results.json`; полный output — `ack-fault-tests.log`. Test01/02 имеют два queued signals; проверены `task.done()`, одно transport invocation и оставшийся pending row. Новых request retry не вводилось.

## Доказанные gaps и границы выводов

### F1 — notifier liveness при SQLite statement failure

`implementation/server.py:1623–1634`: transport result уже получен; UPDATE attempt outcome, post-gate DB writes и final state update не защищены локальной recovery boundary. SQL `RAISE(ABORT)` в test01/02 воспроизводимо выходит из notifier coroutine. `:1641–1649` создаёт notifier один раз; `:1661–1670` health оценивает finalizer/scan worker, не notifier. Существующая очередь от наличия живых detector tasks сама не доставляется.

**Установлено:** необработанный statement error останавливает текущую notifier task и оставляет следующий row pending в fixture. **Не измерено:** частота настоящих DB faults, длительность простоя в установке пользователя, наличие внешнего process supervisor, число/стоимость реальных пропущенных уведомлений. SQL trigger моделирует statement abort, не power loss, disk-full, SQLite corruption или multi-process concurrency. Не утверждается «каждая ошибка SQLite всегда приводит к потерям».

### F2 — durable ACK evidence не участвует в projection

`implementation/server.py:1624–1625` уже сохраняет `delivery_attempts.outcome`. Однако `records():271–280` выводит API acceptance только из optional `observation_journal` и `signals.delivery`. Test03 сохраняет outcome `sent`, затем final status update падает, optional journal отключён. После restart `:152` меняет sending→unknown; сохранённый successful attempt не исчезает, но не читается projection. Это **потеря видимости имеющегося ACK evidence**, не доказательство недоставленного/непрочитанного сообщения.

Строка provenance `durable_attempt_journal` при наличии optional ACK фактически относится к `observation_journal`, не к таблице `delivery_attempts`; тесты это различают. ACK означает принятие API, не получение человеком и не сделку. В test04 durable ACK не существует — вывод unknown там правилен; исправление F2 не должно превращать его в accepted.

## Следующий узкий согласуемый patch, не выполненный здесь

1. Сохранить fail-closed/no-duplicate контракт. Не переводить ambiguous sending/unknown обратно в pending, не повторять исторический entry; не ослаблять final gate/TTL ради liveness.
2. Отдельная notifier health/failure boundary: обнаружение завершившейся task, видимая ошибка и контролируемое восстановление/остановка после DB recovery. Продолжать отправку через неисправную DB без durable claim нельзя. Blind restart без разбора статусов не является исправлением.
3. Разделить durable transport outcome и delivery lifecycle. Проекция должна учитывать успешные attempts по стабильной event identity; отсутствие evidence остаётся unknown. Инвалидация во время запроса не стирает ACK, а добавляет revoked semantics. Повторные 429 attempts и legacy rows требуют явных правил.
4. Acceptance tests уже **желаемого** поведения: fault до/после claim; outcome/final-state failure; cancellation; restart; DB recovery; accepted+revoked; 429→unknown; optional diagnostics failure. Проверить отсутствие duplicates и продвижение следующего безопасного row только после recovery. Затем existing focused/full suites, invariance, clean patch equality и packaging, не только эти шесть characterization cases.

Приоритет P1 по операционной надёжности. Production patch/deploy требует отдельного решения. Новый generic фильтр CCI/RSI/MTF не решает F1/F2.

## Авторская стратегия и честная проверка качества

Свежий web extraction канала `https://www.youtube.com/@igor_kripta` и примера `https://www.youtube.com/watch?v=3ST1jeb3tI4` дал читаемые metadata вместе с 401 marker. В полученном extraction этого этапа **нет transcript**; аудио/кадры не проверены. Описание поддерживает пример пяти волн/наклонной на 1м/5м, но не универсальные CCI20, 15с/7м, ATR buffers или minRR1.5. Прежний browser transcript в ветке остаётся отдельным текстовым evidence с прежними оговорками; его не объявляем заново проверенным на слух. Новых правил автора не выведено.

После инженерной надёжности прежние priorities остаются: causal per-close universe одновременно с coverage/latency (не только sent subset), независимые positive/negative/ambiguous labels автора и одна заранее выбранная ablation. Historical executable evaluation — хронологический development/validation/untouched holdout, purge/embargo по outcome horizon, point-in-time universe, bid/ask после latency, fees/spread/slippage/funding; неизвестный порядок SL/TP в OHLC остаётся ambiguous. Нельзя обещать улучшение precision/recall/PnL без этой проверки.

## Воспроизведение / handoff

1. Из зафиксированного HEAD получить original ZIP и `.py` файлы `projects/bybit-scanner/implementation/` через GitHub connection. Не брать исторический корневой server.py.
2. `prepare_source.py ZIP OVERLAY_DIR NEW_SCRATCH_DIR` извлекает только top-level Python и накладывает Python overlay. Сравнить manifest hashes, скопировать characterization test в scratch.
3. В Python с aiohttp3.14.5 запустить из scratch: `python run_offline_tests.py test_ack_fault_review.py`. Никаких real credentials не требуется. Runner не заменяет OS sandbox.
4. Читать этот delta вместе с актуальным AUDIT-REPORT и read-only revalidation. На этом этапе не запускались full suites/market replay/Windows/install/migration/rollback. Никаких гарантий полноты crash/race proof или готовности deploy нет.
