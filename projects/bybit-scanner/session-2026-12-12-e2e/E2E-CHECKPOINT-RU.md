# Сквозной offline checkpoint — 2026-12-12

Входной head проверен через GitHub: `5254e35a3bef93fccbf6904606db7ee6ad95ffb0`, ветка `tasklet/event-semantics-latency-2026-12-11`.

## Первый результат

Реальный `Scanner` с временной SQLite, `trade → finalizer → put/reconcile → scan_queue/scan_worker → calculate_snapshot/evaluate_async → evaluate/freeze/INSERT → notifier/stale gate → local receiver` воспроизвёл смешанный горизонт. Это уже не только вызов detector API, но всё ещё **синтетический offline witness, не наблюдавшийся live инцидент**.

Фиксированная ordinary OHLC-последовательность из прошлого diagnostic, без поиска цен/настроек. История загружена реальным put; последняя минута проходит через trade как четыре сделки O/H/L/C на каждую 15с свечу. Worker удержан до прихода подтверждённой минуты: управляемый backlog. Finalizer исполняется целиком с реальным grace 3000ms; изменён только источник разрешения sleep/tick. Транспорт Telegram заменён локальным async receiver, optional MTF network enrichment — no-op. Manual candidates выключены как отдельный продукт. Baseline strategy, freshness, equality, pending, dedup, SQLite и stale-delivery gates не подменены. Внешние connect/DNS запрещены; start/REST/WebSocket не запускаются.

| Порядок boundary tick/минуты | offset от 7м close | Сохранено | Локальный ACK |
|---|---|---:|---:|
| minute_first / seconds_first | 0, 1, 2999ms | по 1 | по 1 |
| minute_first / seconds_first | 3000, 3001ms | 0 | 0 |

В шести positive cases trigger close=45,345,000, setup max close=45,360,000: **+15,000ms**. SL=83.84313367346938, RR=33.923420277532585 против common-cutoff reference SL=83.83955816326531, RR=33.64802969189115. После 3с реальный finalizer добавляет последнюю положительную 15с свечу, trigger уже отсутствует (`Ожидание закрытого пробоя наклонной 15с`). Повторное реальное schedule/evaluate не дублирует запись или отправку. Runtime errors=0 во всех 10 случаях.

`delivery='sent'` означает только синтетический local ACK (`LOCAL_RECEIVER_ACCEPTED_NOT_TELEGRAM`), **не Telegram API ACK и не получение человеком**. Большой RR — свойство старого synthetic fixture, не оценка торговли. Доходность/частота/live occurrence не измерены. Производственный код/правила не изменялись.

## Воспроизведение

В Python 3.11+ нужны aiohttp и yarl (текущий запуск Python 3.15; зависимости установлены в sandbox). Исходный ZIP и overlay берутся из входного commit; SHA256 ZIP/engine/server проверяются скриптом до импорта.

```
python projects/bybit-scanner/session-2026-12-12-e2e/e2e_boundary.py --repo . --output /tmp/e2e-result.json
```

Первый запуск не исполнил сценарии из-за отсутствующего aiohttp; после установки зависимостей весь matrix завершился exit0. Ранее заявленные старые тесты не считаются заново выполненными.

## Следующий шаг / ограничения checkpoint

До итогового вывода добавить controls: pending/repair, zero-volume final slot, уже сохранённый setup, worker compute discard/requeue. Сейчас обычный повторный schedule проверяет dedup, но нет отдельной preexisting-record истории. `seconds_first` означает порядок вызова finalizer tick и minute put при одном timestamp; до 3с финальная 15с **ещё не закрывается**, а не заявление, что она уже была доставлена первой.

Исторический seed не проигрывается trade-by-trade; WebSocket parsing/subscription и реальный network ACK не проверены. Нельзя называть это доказанной биржевой частотой, live exploit или влиянием на profitability. Никакой production patch до выбора trigger-time / decision-time контракта.

Файлы: `e2e_boundary.py`, `e2e-result.json`, `e2e-manifest.json`. Первый matrix exit0; следующий этап должен сохранить расширенные results отдельно или обновить с явным журналом проверок. Текущие затраты задачи по recorded summary на момент checkpoint: 150 из 380 (оба потока), минимум 40 оставить на сохранение/review.
