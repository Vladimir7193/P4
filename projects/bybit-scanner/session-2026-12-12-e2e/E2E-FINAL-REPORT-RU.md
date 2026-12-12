# Сквозная граница setup/trigger: offline проверка

2026-12-12. Исходный checkpoint `5254e35a3bef93fccbf6904606db7ee6ad95ffb0`; ветка `tasklet/event-semantics-latency-2026-12-11`. Первый сохранённый checkpoint `47c1fba74102c9a2151817d799c6e4fd0941ac3b` проверен через GitHub. Production, настройки, формулы, deployment, merge и сделки не менялись.

## Вывод

**Смешанный event-time горизонт достижим в синтетическом offline прохождении реального Scanner до SQLite и безопасного локального получателя.** При задержке обработки queue последняя подтверждённая минута может уже включать закрывшуюся 7м свечу, пока finalizer законно ждёт свои 3 секунды перед добавлением последней 15с свечи. Старый trigger и новый ATR тогда сосуществуют в неизменном snapshot, проходят equality guard и stale-delivery checks.

Это существенно сильнее прежнего изолированного detector API witness, но **не доказательство исторического/live инцидента, частоты, вероятности исполнения или ущерба доходности**. `sent` в этой проверке — только ответ локального receiver, не Telegram API ACK и не получение человеком. Все inputs известны к моменту расчёта: не «будущее относительно now».

## Важное исправление первого checkpoint

Первый `e2e_boundary.py` и `e2e-result.json` в commit `47c1fba…` оставлены неизменными для аудита, но **superseded** для доказательной базы: при последовательной подаче OHLC-prints controlled `now` кратко отступал на 2999ms между барами. Это дефект harness, не scanner. Итоговый `e2e_boundary_controls.py` подаёт четыре prints на bar+4000…4003ms, после tick предыдущего закрытия на bar+3000ms. Любое уменьшение clock запрещено assertion `advance`. Итоговые результаты заново воспроизведены с этим исправлением; вывод первой матрицы не изменился. Для продолжения использовать только controls-версию.

## Что именно реально исполнялось

1. Исходный ZIP и **полный Python overlay** входного commit; до импорта проверяется SHA256 ZIP, engine и server. ZIP: `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Все Python overlay hashes входят в JSON результата.
2. Импорт настоящего server, создание `Scanner` в чистом temporary directory: настоящие SQLite tables, triggers, journal, observation_inputs, delivery_safety/attempts.
3. Исторический synthetic prefix загружен через настоящий `put`; последняя минута проиграна через `trade`, затем целиком исполняемый `finalizer` с исходным `timestamp+18000<=now`. Minute ingress использует тот же `put(symbol,60,...)`, что подтверждённый WebSocket kline, включая настоящий reconcile.
4. Настоящие `queue_symbol`, `scan_queue`, `scan_worker`, threaded `calculate_snapshot`, `evaluate_async` equality/discard/requeue, `evaluate`, `freeze_event`, `INSERT OR IGNORE` и persistence.
5. Настоящий `notifier` с baseline freshness/P3/stale gates, claims и attempts journal до/после local send. Истинный Telegram transport заменён async receiver с явным `LOCAL_RECEIVER_ACCEPTED_NOT_TELEGRAM`.

Подмены ограничены источником now, разрешениями finalizer sleep/tick, управляемым моментом старта worker, optional MTF network enrichment=no-op и local transport. Manual candidates выключены как отдельный продукт, baseline strategy gates не менялись. `synchronized` использует исходный guard с offset/last_sync; wall/monotonic — реальные. `start`, REST, WebSocket loop и веб-сервер не запускались; внешние socket connect, create_connection и DNS запрещены на время сценариев. Никакие private settings/proxy-файлы из ZIP не извлекались.

## Предзаданная матрица и controls

| Сценарий | Наблюдение |
|---|---|
| positive-volume final15, minute→tick, offsets 0/1/2999ms | по 1 mixed signal, 1 local ACK |
| positive-volume final15, tick→minute, offsets 0/1/2999ms | по 1 mixed signal, 1 local ACK |
| оба порядка, offsets 3000/3001ms | 0 signals / ACK: финальный 15с закрыт, fresh-cross больше нет |
| setup уже сохранён до будущей минуты, +1ms | 1 прежняя запись со старым SL; не перезаписывается, 1 local ACK |
| minute update при calculation in flight, +1ms | реальный `discarded_after_compute → schedule → accepted_current`; mixed signal после пересчёта |
| явный pending, +1ms → proof на +3000ms | guard_blocked, 0 signals; настоящий reconcile очищает pending, финальный бар уже снимает trigger |
| отсутствующий zero-volume final15, +1ms | mixed signal достигает local receiver |
| тот же zero slot, +3000ms | настоящий reconcile восстанавливает 1 zero slot; 0 signals / ACK |

Итого 15 сценариев. Повторное schedule/evaluate включено в каждый: количество записей не меняется, receiver вызван не более одного раза. Подробные trace, phases, recovery counters, frozen-input provenance — в `e2e-controls-result.json`.

Финальная controls-версия с полным overlay выполнена дважды: exit0, JSON побайтово одинаков, runtime_errors=0 во всех случаях, monotonic-clock и anchors assertions прошли. Отдельно выполнены 42 теста из `test_reliability_delivery`, `test_stale_delivery`, `test_candle_recovery`: 0 failures/errors/skips, exit0; результаты в `regression-result.json`. Оба новых скрипта прошли py_compile. Это узкие регрессии, не повтор полного production suite и не live run. Recorded расходы задачи на момент завершения экспериментов: 273 из 380 (оба потока); новые эксперименты остановлены, остаток зарезервирован на review/сохранение.

`tick→minute` означает порядок выполнения при одинаковом controlled timestamp. До grace+3000 это **не** сценарий «последняя 15с уже закрыта»: именно исходная grace не даёт ей закрыться. Backlog означает, что scheduled trigger window ещё не был вычислен/сохранён до прихода следующей минуты; не доказывает, что так происходит в реальной нагрузке. Отдельный preexisting control показывает: своевременно сохранённый setup дедупликация защищает от замены SL, а не превращает его в mixed запись.

## Числа и неизменность anchors

Trigger close `45,345,000`; новый 7м setup close `45,360,000`, превышение **15,000ms**. Common-cutoff reference setup close `44,940,000` (−405,000ms). `setup_id=long:43680000` и `setup.confirmed_at=44,940,000` неизменны.

| Данные setup | ATR | SL | RR |
|---|---:|---:|---:|
| prefix, доступный к trigger close | 1.0696122448979548 | 83.83955816326531 | 33.64802969189115 |
| последняя 7м закрылась через 15с | 1.0457755102040767 | 83.84313367346938 | 33.923420277532585 |

Entry=84.28, target=99.1. Все 7м wave points и оба local15 line anchors сравниваются assertions с common-cutoff reference; они одинаковы для всех сохранённых signals. ATR восстановлен из **сохранённых observation_inputs конкретной записи**, не из более позднего mutable cache. Таким образом отличается не degree/anchor, а актуальный ATR последней setup-версии. Большие RR обусловлены старым synthetic fixture; это не реалистичная оценка стратегии. Настройки и цены не оптимизировались.

## Где это следует из исходного кода

- `server.py:686–700`: confirmed minute `put` меняет minutes и вызывает reconcile, но без обязательного ожидания minute+3s перед обновлением самого minute snapshot.
- `server.py:488–545`: minute proof ждёт close+3s; само отсутствие ещё не доказанного slot не создаёт pending автоматически в каждом normal path.
- `server.py:1181–1237`: finalizer закрывает positive 15s только с grace3s; периодическая queue не замораживает inputs в момент schedule.
- `server.py:1096–1105`: setup рассчитывается из последней minutes истории независимо от latest trigger close. `engine.py:182` ATR использует всю setup history; `engine.py:294–309` ATR влияет на gates/SL/RR, а event time остаётся close последней15с.
- `server.py:1130–1151`: equality guard исправно отбрасывает изменившийся snapshot; повторный расчёт может принять **уже стабильный mixed snapshot**. Не убирать guard.
- `server.py:1047–1064`: настоящий frozen record и UNIQUE(symbol,setup_id) сохраняют первый сигнал. `server.py:1512–1640`: delivery safety оценивает наблюдённые price touches, freshness и source generation, а не общий causal cutoff setup/trigger.

## Рекомендация для улучшения качества — без неподтверждённого patch

Сначала выбрать продуктовый контракт:

1. **Trigger-time:** все setup/formula inputs должны быть доступны к trigger close. Ввести causal-cutoff invariant, используя max availability всей setup-версии, не только pivot confirmed_at. В shadow сравнении вычислять immutable prefix и baseline на одном event universe, фиксируя расхождения SL/eligibility/coverage/delay.
2. **Decision-time:** свежий setup допустим, но signal возник на detection/decision, не задним числом на trigger close. Сохранять decision_at и max input available_at; прошлый close — reference price, не исполнимая entry.

Выбор меняет смысл сигналов и может менять coverage; его нельзя подменять косметическим переименованием. Простое ожидание следующей15с не рекомендовано: этот witness показывает потерю fresh-cross после grace, а не бесплатное исправление. Существующие pending/reconcile/stale/ACK/equality guards сохранять.

После выбора — минимальный production patch с отдельным одобрением, regression invariant и shadow сравнение на реальном recorded stream: clock order, queue delay, setup max available_at, accepted/persisted/delivery decision, preexisting dedup. Сначала измерить **реальную частоту**; затем качество по независимым labels и chronological holdout. Для profitability нужны исполнимые bid/ask, fees/slippage/funding и неоднозначное SL/TP ordering. Сейчас нет доказанного роста winrate/precision/netR и нет основания менять ATR/minRR/TF по одному fixture. YouTube/прокси в этом этапе не использовались.

## Воспроизведение и продолжение

Использовать ZIP и implementation overlay из `5254e35…` (дальнейшие checkpoint commits добавляют только research docs/tests). Зависимости: Python 3.11+, aiohttp, yarl. Запуск из корня репозитория:

```
python projects/bybit-scanner/session-2026-12-12-e2e/e2e_boundary_controls.py --repo . --output /tmp/e2e-controls.json
python projects/bybit-scanner/session-2026-12-12-e2e/regressions.py --repo . --output /tmp/regressions.json
```

Ограничения: исторический seed не trade-by-trade; только boundary minute. WebSocket parser/subscription scheduling не моделировались. Четыре OHLC-prints — синтетический согласованный путь, не tape биржи. Управляемые scheduling случаи доказывают возможность состояния в реальном коде при выбранных входах, не его частоту. Следующий этап не должен повторять общий аудит/AV acquisition; начать с выбора контракта и проектирования shadow сбора реальных event-time inputs.
