# Проверка public bridge — 12.12.2026

**Исходное состояние:** `b0fa00c75a481b6c21d34ff342f2ee88f536c501`, ветка `tasklet/event-semantics-latency-2026-12-11`. Это продолжение WIP, а не готовый Windows-релиз. Предыдущий EMERGENCY-HANDOFF сохранён как исторический документ; текущие результаты — здесь.

## Сделано и проверено

Изучены draft `windows-research`, native adapter, их README/handoff, временные guards core и прежняя частичная верификация правил. Подтверждено наличие 32 файлов draft. Исправлены только изолированный `research/live_bridge.py` и его тесты; bundled core, стратегия, production/main, торговые параметры и notifier не менялись.

1. **Настоящий ACK deadline.** Раньше 15 секунд проверялись только при очередном входящем сообщении: при тишине можно было ждать до транспортного timeout30s, а не заявленных15s. Теперь ожидание независимо ограничено монотонным deadline; неправильные ACK не продлевают срок и не разрешают ingest.
2. **Независимый надзор за bootstrap.** Раньше завершённая ошибка REST bootstrap обнаруживалась только на следующем WS payload. Теперь supervisor одновременно ждёт receive, stop и bootstrap. Ошибка немедленно завершает транспортную сессию; reset снимает ready/quote. Отдельный watchdog420s ограничивает зависание bootstrap даже при непрерывном WS потоке. Это эксплуатационный лимит, не обещание длительности прогрева или стратегии.
3. **Безопасная отмена.** Stop прерывает тихий receive; receive/bootstrap/stop tasks отменяются и await-ятся. После ACK reconnect backoff снова2s; regression проверяет последовательность2,4,2s после двух неудач и успешного ACK с последующей ошибкой.
4. **Прогрев относится к текущей генерации.** Смена temporal generation/потеря синхронизации во время bootstrap не может отметить историю ready. Status теперь отдельно показывает retained fine cache и contiguous suffix после reset boundary, последнюю границу закрытия и свежесть suffix. Это информационные поля, не замена admission/warmup guards. Старые fine больше не отображаются как текущий прогрев240/240.

## Воспроизводимость

Linux, Python3.15.1, aiohttp3.14.5. Первый запуск исходных тестов упал из-за отсутствующей aiohttp; после установки точной зависимости:
- исходные **16/16 PASS**,2.636s;
- после исправлений **25/25 PASS**,3.829s:16 старых+9 новых; synthetic positive bridge→native finalizer/worker→shadow остаются PASS;
- полный исходный candidate ZIP: **535/535 PASS**,13.962s, через его `run_offline_tests.py` с сетевым guard. Это регрессия неизменённого candidate, а не535 новых tests bridge;
- `compileall` для сборки PASS; файлы bundled core по байтам совпадают с b0fa00c.

Логи: `evidence/review-2026-12-12/`. Манифест фиксирует SHA256 исходников/логов этого этапа. Тайминги тестов не являются задержкой биржи или SLA. Тесты supervisor используют fake WS/REST; native positive controls синтетические, не рыночные сделки.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
# Полная535 регрессия — в ранее сохранённом candidate ZIP:
# projects/bybit-scanner/session-2026-12-12-resume/Bybit-Scanner-A-QUEUE-CANDIDATE-2026-12-12.zip
# распаковать и выполнить python run_offline_tests.py
```

## Чего результат не доказывает

Не доказано увеличение precision/recall/доходности. Новые guards уменьшают риск скрытого сбоя входного процесса и ложного отображения прогрева, но **не являются новым торговым фильтром**. Shadow R/R по-прежнему считает bid/ask и сценарии0/5bps комиссии на сторону и0/2bps неблагоприятного проскальзывания на каждую ногу; это предположения, не исполненные сделки. Funding, depth/size/impact/fills не моделируются. Core R/R и правила не изменены.

В этой сессии новые правила Игоря Андреева не подтверждались. Сохранённый `RULE-VERIFICATION-PARTIAL-MEDIA-CHECKPOINT-2026-12-12-RU.md` сообщает неполный AV и непроверенную обязательность retest/двух пробоев/точных anchors. Его таблица — направления проверки, не спецификация автора. Не превращать эти гипотезы в обязательные фильтры.

Windows CMD/BAT runtime, установка на Windows и Python3.11–3.14 не проверены. ZIP для пользователя не собран: упаковка без Windows acceptance создала бы ложное ощущение готовности. Полный час непрерывного fine warmup,75ч minute history, длительная запись, holdout и original/candidate paired replay не выполнены. Бounded live smoke, если будет выполнен, фиксируется отдельным документом и не закрывает эти условия. Торговля и уведомления не включались.

## Продолжение по приоритетам

1. **Подтверждённая инженерная необходимость:** public-only bounded live smoke с сохранением clock/ACK/bootstrap/reset/clean-end; затем Windows acceptance, clean unpack, setup tests, export integrity, зависимости и руководство. Проверить также неожиданный сбой до создания Scanner/ledger, экспорт во время активной записи, clock/reset/gaps и supervisor endurance. Не объявлять весь lifecycle полностью audited.
2. **Измерение качества, прежде чем фильтры:** на стабильном supervised host заранее зафиксировать symbol, границы warmup≥1ч после последнего ACK/reset и отдельного evaluation window, сборку, fees/slip, universe ожидаемых closes. Неполные периоды — unknown/invalid, не ноль сигналов. Сохранять immutable availability, generation, ticket/event/prefix linkage и актуальную BBO. Затем original/candidate causal paired replay без lookahead и с independent denominator; реальную частоту ухудшения executable R/R пока не знаем.
3. **Верификация стратегии:** получить/проверить непрерывный original AV0:10–1:35 указанного ранее видео, сопоставить речь, реальные свечи/TF, anchors и моменты доступности; retest, вложенность мини-пяти и последовательность пробоев оставить гипотезами до подтверждения. Не переносить пример на универсальное правило.
4. **Только после этого** отдельный preregistered holdout для одного обоснованного изменения. Не смешивать retest/P3/встречную ликвидность и не выбирать пороги по тому же holdout. Публиковать unknown/censored counts, paired результаты и ограничения, без обещаний прибыли.

Продолжать с commit, содержащего этот документ, а не повторно с b0fa00c. Не запускать `core/server.py`, `Scanner.start()` или notifier; допустим только изолированный public research runner после принятия перечисленных ограничений.
