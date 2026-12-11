# Качество сигналов: новые проверяемые причины и приоритеты

11.12.2026. Только аналитика, без изменения production/test-кода scanner в репозитории. Входной commit `e72022be7d12af2b5ba964467f1961ef21208027`; исходный ZIP SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. База — внутренняя папка ZIP `Bybit-Scanner-MANUAL-MTF` + current `implementation/`. Корневой исторический server.py не анализируем как установленную версию.

Этот документ продолжает RULES-AUDIT/AUTHOR-SOURCES-AUDIT и FINAL-INTEGRATION-G1-G2, а не повторяет их. G1/G2 уже реализованы. Не предлагается снова внедрять их. Нет реальных labels, bid/ask, live workload и авторски выверенных численных примеров: **частота ложных/поздних сигналов и прирост качества неизвестны**.

## 1. Сначала определить, что значит «ложный»

- `manual_candidate`: приглашение к ручному анализу, не вход; отсутствие последующего entry не делает его false positive автоматически.
- `baseline_code_entry`: факт выполнения экспериментального алгоритма. Не авторская сделка, не fill. Убыточный исход сам по себе не доказывает ошибку кода.
- Operational stale alert: сообщение приходит, когда прежние цена/stop/target уже неактуальны. Это отдельно от правильности исторического trigger.
- Source disagreement: независимая разметка автора/аналитиков не согласна со степенью/наклонной/контекстом scanner. Нужны labels, иначе precision/recall вычислять нельзя.

Считать полный event universe, eligible и фактически API-accepted subsets отдельно. Нельзя оценивать стратегию по одним отправленным сообщениям: TTL, P3 strict, ошибки и очереди создают selection bias.

## 2. Новые конкретные механизмы

Все ссылки `I/` ниже означают `projects/bybit-scanner/implementation/` на входном commit. `Z/` — оригинальные файлы внутри ZIP. Номера строк не относятся к старому корневому коду. Диагностический runner и численные результаты: `results/signal-quality-2026-12-11/quality_diagnostics.py`, `quality-diagnostics.json`.

### Q1 — исторический trigger может быть отправлен после прохождения stop

**Доказано:** `I/server.py:1437–1474,1491–1504` проверяет TTL 90с, config, P3, pending state, но не сравнивает актуальную цену/последующие закрытые свечи с сохранёнными stop/target. В отличие от manual candidates (`1367–1431`), здесь нет повторного current_setup-ID guard. Обработчики repair/reconnect отменяют pending signals (`390–393,413–425,535–553`), но нормальный `put(...,15,...)` сам не вызывает такую отмену (`626–639`). Поэтому нельзя утверждать, что любой текущий рыночный ход отзывает queued event.

**Новая synthetic демонстрация:** сначала настоящий кодовый entry из штатного fixture: entry=97, stop=93.45. Затем обычный новый 15с bar через `put`, low=92.45, close=92.95. В возрасте 18с от trigger notifier вызывает mock Telegram один раз, состояние `sent`. Сетевого запроса нет. Это не тест реальной торговли/исполнения.

**Интерпретация:** для журнала исторических событий поведение может быть правильным; для действия «войти сейчас» — существенный риск stale interpretation. Это не новый баг G1/G2: тот же путь был в `Z/server.py:1204+` (TTL `1219,1234`). Не переопределять baseline event задним числом.

**Приоритет P1:** согласовать отдельный advisory lifecycle `actionability_at_attempt`: stop/target traversed, reference age, current-price unavailable. При отсутствии котировок оставлять unknown. Решение подавлять/отдельно помечать сообщение — изменение notification policy и требует отдельного разрешения и replay сравнения; исторический trigger сохранять. Не использовать последующий bar до фактического момента попытки.

### Q2 — single latest-snapshot worker может пропустить однобарный fresh cross

**Доказано чтением:** `I/engine.py:265–291` проверяет только последнюю пару закрытых 15с bars и требует fresh cross, а не состояние за линией. `I/server.py:1081–1104` — один последовательный scan_worker, queue coalescing по symbol. Snapshot при обновлении данных отбрасывается и symbol ставится заново (`1047–1079`), расчёт всех промежуточных закрытий не выполняется.

**Новая synthetic демонстрация:** штатный `entry_fixture` на prefix N даёт entry; после добавления одного непрерывного bar на N+1 — уже «Ожидание закрытого пробоя». Если prefix N не был вычислен, N+1 его не восстановит. Это доказывает механизм, **но не наличие перегрузки в реальном запуске**. Полный scheduler race/100 symbols здесь не моделировался.

Уже было в ZIP: `Z/engine.py:265–291`, `Z/server.py:902–940`. G1/G2 не создали этот алгоритм. Их синхронный overhead может повысить риск отставания, но это гипотеза, не измеренный live факт.

**P1:** отдельный prefix-coverage аудит: expected eligible closed-bar evaluations, evaluated, superseded, skipped, delay и max queue age. После отдельного разрешения сравнить bounded per-close replay versus current latest-only; старые пропущенные triggers помечать как late research events, не догоняющие торговые входы. Replay не должен пересчитывать прошлые события с будущими опорами/историей.

### Q3 — informational enrichment находится на критическом пути и перед сигналом

**Доказано:** notifier сначала ждёт manual candidate (`I/server.py:1442`), включая его enrichment и pacing (`1394,1435`), затем signal enrichment (`1462`). При отсутствии native cache history60/history240 запрашиваются parallel, но внутри одного 8с timeout (`1273–1304`). Сам `analyze_liquidity` после этого await вынесен за scope timeout (`1313–1314`): «8с» — не жёсткий upper bound всей операции, serialization/persist/формула тоже требуют времени. Telegram timeout 15с (`1218–1220`) и retry_after (`1227–1229,1504`) также блокируют единственный notifier.

В burst при пустом кеше candidate+signal history ожидания могут последовательно занять около 8+8с **до учёта** Telegram/вычислений/pacing. Это иллюстрация состава времени, не прогноз p95 и не гарантированный максимум. Порядок/timeout уже были в ZIP (`Z/server.py:1102–1105,1209,1229+`).

**Новое в overlay:** snapshot/canonical hash/detach и SQLite persist синхронны (`I/server.py:1307–1314,1329–1344`). Предыдущий сохранённый benchmark large p50~94ms — старый synthetic результат, не наш новый live замер. Без ограничения всего enrichment медленная формула/диск могут продлить ожидание; запись на event loop способна задерживать также finalizer и scans. В этой сессии throughput не измерялся.

**P1, отдельный дизайн:** bounded enrichment budget/отдельная диагностическая очередь, либо своевременное baseline сообщение с liquidity=unknown и отдельным assessment. Это меняет порядок/содержание сообщений, поэтому сейчас не реализуется. Acceptance: no additional fetch, bounded queue/memory, no silent losses, old event/entry/P3 invariant, explicit enrichment failures, measured p95/p99 under burst. Не ослаблять continuity или clock guards ради скорости.

### Q4 — close сравнивается с линией в bar-open, не в close-time

**Доказано:** `I/engine.py:285–289,317–322`: line anchors стоят на bar-open timestamps, price=closed bar close, projection_at=bar_open. То же в `Z/engine.py:285–289`. Это осознанно экспонировано evidence; не скрытый lookahead.

**Новый численный пример с той же парой anchors:** slope=-0.000047619047619/мс; line(open)=95.7642857143; line(close)=95.05; closed price=95.4071428571. При подходящем previous close current convention даёт no-cross, close-time convention — cross. Сдвиг порога за 15с равен `slope*15000` (по модулю 0.7142857143). Для наклонов другого направления аналогично меняется классификация.

**Не доказано:** какая convention соответствует намерению автора/графическому инструменту. Candle chart обычно размещает OHLC на timestamp открытия, поэтому просто перенести сравнение на close-time не является автоматически исправлением. **P2:** label both conventions observationally на заранее замороженных примерах, сверить с непрерывным графиком/доступными anchors. Любая смена формулы — отдельная гипотеза, не косметика.

### Q5 — часть «опоздания» встроена в causal confirmation, а не сеть

`I/engine.py:105–113,245–247`: default pivot wing2 на 7м доступен лишь после закрытия двух правых свечей. От open pivot-bar до availability — 21 минута, от неизвестного внутрисвечного экстремума примерно 14–21 минута, затем нужен post-confirmation 15с trigger. Для локальных опор `pivots(data[:-1],2)` (`269`) сознательно исключает trigger bar: самая поздняя right-wing bar — previous, что не даёт опоре формироваться на самом trigger.

Это causal trade-off, не баг и не предложение уменьшить wing. Измерять отдельно `extremum→available`, `available→trigger`, `trigger-close→detection`, `detection→attempt`. При включённом oscillator_pivots div_right5 может добавить ожидание; конкретный delay считать по recorded confirmed_at, а не единой оценке. На native TF тот же wing2 означает часы, не минуты (правила переиспользуются `I/manual_timeframes.py:29–39`).

## 3. Разобран последний red test, но код не исправлялся

Свежий узкий прогон: **17 tests / 1 failure**, как и прежний status. `I/test_mtf_snapshot.py:156–162` create() заменяет clock на ~320 часов из MTF fixture, но оставляет minute history от базового entry fixture (`I/test_manual_candidates.py:17–29`). Возраст последней minute на notification check = **1,151,103,000мс**, при разрешённых 90,000мс (`I/server.py:1383–1389`). Поэтому revoked правильно возникает **до enrichment**; fault INSERT не достигается.

Test-only контроль 2×2, production/tests репозитория не менялись:

| Minute fixture | Evidence INSERT fault | Delivery | Mock Telegram | Evidence |
|---|---|---|---:|---|
| исходная stale | нет | revoked | 0 | 0 rows, capture отсутствует |
| исходная stale | да | revoked | 0 | 0 rows, capture отсутствует |
| синхронизирована только в diagnostic runner | нет | sent | 1 | stored, 1 row |
| синхронизирована только в diagnostic runner | да | sent | 1 | not_stored_observation_failure, 0 rows |

**Вывод:** конкретный red assertion — дефект предпосылок теста, не доказательство регрессии fallback. При валидных guards narrow fault path `server.py:1329–1344` работает. Это не независимое доказательство всех SQLite/global-DB/commit/crash failure modes. Не ослаблять production freshness guard и не менять expected sent→revoked: тогда тест перестанет проверять fallback. Следующий разрешённый test-only fix — valid minute fixture + assertion, что injection достигнут. Full suite остаётся red до отдельной правки/прогона.

## 4. Ранжирование

1. **P0:** корректный test fixture/fault reached acceptance и чистое применение final patch (последнее здесь не проверялось). Не деплоить red branch. Производственные правила не трогать.
2. **P1 operational quality:** Q1 actionability semantics, Q2 prefix coverage, Q3 critical-path budget/load. Это более конкретные первичные эксперименты, чем добавление ещё индикаторов. Измерить прежде, чем менять policy/architecture.
3. **P2 strategy fidelity:** Q4 convention/line choice, degree/local-five, source-backed examples. Существующий RULES-AUDIT уже показал отсутствие доказанных универсальных CCI/ATR/RR/P3 правил автора. Не называть новые пороги «методикой Андреева».
4. **P3 rule hypotheses:** только preregistered ablations и chronological holdout по отдельному плану. Не обещать precision/доходность; текущие 100 candidates не tuning/test set.

Публичный канал в этой сессии повторно не скрейпился: использован сохранённый AUTHOR-SOURCES-AUDIT с его URL/ограничениями. Аудио/непрерывный график не проверялись. Все новые выводы — о текущем коде и synthetic fixtures, не о торговых способностях автора.
