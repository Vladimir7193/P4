# Stage 1 — offline scheduler / accounting / latency

11.12.2026. Input code `01d8789957ca9650cc99f5d5887c5a70f66b121d`; та же ветка. **Узкий этап завершён; production не изменён.** 18 deterministic tests OK; 6 bounded workload runs OK. Не deployment approval, не рыночная оценка и не реализация stale-защиты.

## Новая дельта и метод

Переиспользован неизменный scheduler7 harness из `results/accounting-2026-12-11/`. Исходные AST-тела scan_observe/evaluate/calculate_snapshot/evaluate_async/queue_symbol/scan_worker и notifier исполняются без импорта/запуска server. Entry formula настоящая; higher-TF setup фиксирован fixture. Evidence/manual-candidate/bootstrap/transport заменены заглушками. В каждом workload отдельный временный SQLite файл; внешние socket connect/DNS запрещены до imports. Это Python guard, не OS sandbox. Настройки/данные/секреты не извлекались.

Детерминированные LONG и SHORT: timely control, queued supersession, positive in-flight discard, minute-only retry, repeated-prefix dedup, rules-change discard, instrumentation failure, generation reset и трёх-prefix burst. **18/18 OK, 0.185с.** Два failure-isolation теста проверяют результат напрямую; в deterministic.json 16 snapshot rows, не 18. В трёх-prefix burst два superseded_before_start и один accepted_current, baseline signals=0. При reset старая identity generation_ended, новая accepted_current; baseline=1. Это доказывает выбранные synthetic schedules, не частоту рынка.

Нагрузка: один настоящий scan_worker (как в source start()), параллельно настоящий notifier с mock enrichment/send и heartbeat; **100 queued symbols ×45 rounds**, три on/off пары с чередованием порядка. Раунды разделены drain barrier; fake market clock двигается на15с только после drain. Это НЕ100 workers и НЕ concurrent reset/retry storm: reset/retry проверены отдельно deterministic. Все шесть runs дали одинаковый SHA256 semantic signal payloads, по100 baseline fixture signals и100 mock-sent. Проверка сравнивает реальный entry/levels/metadata payload; она не доказывает timing invariance.

## Identity accounting отдельно от attempts и сигналов

В каждом telemetry-on run:

| Проверка | Результат |
|---|---:|
| Expected observed identities | 4500 |
| Cumulative started / computed / accepted attempts | 4500 /4500 /4500 |
| Retained identities / evaluated retained | 4096 /4096 |
| Evicted records | 404 |
| Pending eviction / unmatched updates / instrumentation errors | 0 /0 /0 |
| Retained outcomes | accepted_current:4096 |

Conservation здесь 4500=4096+404. Не было скрытого исчезновения retained accounting в проверенном workload. Большинство accepted evaluations отрицательны: **4500 accepted !=4500 entry signals и не100% recall**. Первые100 fixture positives сохранены и mock-sent; далее fresh-cross исчезает. Actual missing-positive schedules изучаются deterministic, а не выводятся из throughput. Universe начинается с latest observed close per scope; отсутствующие inputs/exchange closes вне universe остаются unknown. Evicted identities не восстановить из counters. Actionability attempt capacity256 не насыщена (100 sends); долговечный журнал, рестарт и full HTTP export не проверялись.

## Реальные monotonic timings, миллисекунды

Ниже диапазон трёх **per-run percentiles**, не объединённый percentile. Полные значения и sample counts — workloads.json. Fake-clock close age не выдаётся за реальную latency; close→detect и close→send в реальном рынке **не измерены**.

| Метрика | OFF p50 /p95 /max | ON p50 /p95 /max |
|---|---|---|
| schedule→worker start, n4500/run | 8.856–9.408 /17.664–18.930 /84.122–114.144 | 49.613–52.649 /89.695–93.799 /112.203–124.620 |
| calculate thread, n4500/run | 0.086–0.091 /0.104–0.119 /0.246–0.363 | 0.092–0.094 /0.123–0.149 /0.294–0.456 |
| evaluate_async wall, n4500/run | 0.170–0.179 /0.199–0.229 /1.113–11.808 | 0.603–0.651 /0.941–1.081 /1.610–4.629 |
| event-loop lag, 2ms heartbeat | 0.112–0.179 /0.407–1.176 /0.918–4.570 | 0.260–0.319 /0.911–1.009 /83.547–92.800 |
| accounting snapshot+JSON, n10/run | 0.015–0.019 /0.023–0.031 /0.023–0.031 | 10.761–11.211 /17.927–18.726 /17.927–18.726 |

ON final snapshot JSON ~2,249,117–2,249,246 bytes. OFF serializes null (4bytes), то есть comparison включает всю стоимость accounting, а не одинаковый объём вывода. export() синхронен без await: после enqueue он снимает queued state и блокирует loop; специально paused in-flight export не проверен. Это accounting-only snapshot+JSON, **не** `/api/latency-export` с observation DB и HTTP.

| Pair | OFF wall /ON wall, ms | ON−OFF CPU, ms | ON−OFF wall |
|---|---:|---:|---:|
| 0 | 989.90 /5518.90 | 3668.76 | +457.52% |
| 1 | 1923.94 /5624.86 | 3709.63 | +192.36% |
| 2 | 1875.59 /5650.91 | 3769.03 | +201.29% |

**Практический вывод:** в этом сжатом synthetic workload telemetry не бесплатна: CPU прибавка ~3.67–3.77с на4500 evaluations; schedule wait и max loop lag выросли. Это основание отдельно обсудить уменьшение observational overhead, не менять сигнал/TTL и не объявлять production regression/SLA. Wall% не чистая стоимость функции: notifier имеет реальный idle sleep(1), mock-send время зависит от того, успел ли worker до idle polling. Именно поэтому detection→mock-attempt p95 около1000–1001мс в5 runs, но55.57мс в первом OFF; эти числа не Telegram latency. Mock enrichment/send только yield; их per-run timings сохранены, но не моделируют сеть. No warm-up exclusion, n=3, process shares sandbox; статистическая уверенность не заявляется.

Peak RSS 43,888–65,220KiB — накопительный process high-water, не attributed memory telemetry. Нет paired isolated memory delta. Окружение Python3.15.1, SQLite3.46.1, Linux x86_64/glibc2.41; точные timestamps/source hashes/runner hashes в manifest.json. Итоговый runner выполнялся20:29:55Z–20:30:18Z.

## Ошибки самого диагностического runner и review

Первый запуск ошибочно вложил unittest.IsolatedAsyncioTestCase в уже running asyncio loop и остановился до проверки стратегии. Исходные run.log/manifest сохранены в initial-run/. В runner deterministic suite перенесён перед asyncio.run. Независимый read-only reviewer также выявил inherited substring assertion в имени нового triple-prefix test; имя исправлено до итогового прогона. Production не трогался. Reviewer не выполнял тесты; после исправлений новых blockers не установил, перечисленные выше ограничения включены в отчёт. Это не независимое воспроизведение результатов.

## Воспроизведение и следующий decision

Использовать проверенный original ZIP и canonical implementation указанного input commit, не root source и не settings/data. stdlib only:

```sh
python prepare_source.py /absolute/original.zip /absolute/implementation /new/isolated-source
python stage1.py /new/isolated-source /new/results
```

Рядом с stage1.py нужен неизменный accounting_scheduler_tests.py. Первый command проверяет ZIP/source hashes из manifest. Новый destination/output избегает перезаписи сохранённых evidence. Числа времени не обязаны повториться; assertions/semantic payload equality должны воспроизводиться.

Сохранены runner, dependency harness, source preparer, per-run aggregates, deterministic snapshots/log, summary, manifest и initial failure. Per-event raw monotonic samples не сохранены — только per-run sample counts/percentiles; не делать повторную агрегацию percentiles как raw data. Full scanner482 suite и patch rebuild не повторялись, потому что production overlay/production tests/patch не изменялись. Старый482 green остаётся историческим.

Stage2 stale policy **не реализована**. Уже существующие90с/enable/P3 rechecks не устранены. Следующее отдельное решение: как трактовать observed stop/target, unknown/gaps, retries/races и где защищать historical notification; одновременно не скрывать missed-prefix coverage низким persisted-event p95. Возможная optimization telemetry — тоже только после решения, не в этом этапе. Нет Bybit/Telegram/proxy/live/торговли/main/PR/merge/deploy.
