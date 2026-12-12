# Независимый итоговый аудит качества сигналов — 12.12.2026

## Решение
**Сначала согласовать временной смысл сигнала и измерить полноту отбора; затем сверить волны/опоры с авторскими примерами; только после этого испытывать один новый торговый фильтр.** Сейчас нет доказанного улучшения precision/winrate/netR и нет основания просто повышать RR, менять CCI на RSI либо делать retest обязательным. Отдельно подтверждены два неисправленных operational P1 доставки. Продуктовый код в этой работе не менялся.

## Baseline и реально выполненная проверка
Входной commit [7efd6bffc38c67f2346ee84985f675ede8d443e5](https://github.com/Vladimir7193/P4/commit/7efd6bffc38c67f2346ee84985f675ede8d443e5), main `b68017914d9ab689445f4c9de274b617609003f4` (54 commits behind branch). Исходный ZIP: 11 823 313 bytes/277 entries, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Актуальный проверяемый профиль: выбранные source/test assets ZIP + 17 файлов `implementation/`, **не исторические корневые engine/server GitHub**. Реальная установленная пользователем сборка и effective rules не предоставлены.

Свежие результаты этой сверки, не переписанные старые заявления:
- canonical `observation.patch` clean apply `--batch --fuzz=0 -p1`: **PASS, 78 selected assets name/SHA256 equality** с ZIP+overlay;
- **501 full offline tests OK**, **19 focused stale-delivery tests OK**;
- detector invariance против ZIP: **1490 entry comparisons (150 positive), 864 setup comparisons, 680 full prefixes, 2 frozen-prefix checks PASS**;
- **6 ACK fault characterization tests OK** — намеренно подтверждают текущее дефектное поведение, это не acceptance исправления;
- **15 dual-clock oracle tests OK** — research selection oracle, не интеграция в Scanner;
- реальные Scanner E2E boundary controls: **15 synthetic cases, 9 persisted signals/9 local receiver ACK, runtime_errors=0**; все поля результата совпали с сохранённым evidence, кроме Python version;
- paired snapshot injection на **archive и overlay**: в каждом arm по одной записи, delivery=off. Archive JSON совпал полностью с сохранённым, overlay отличается только добавленным `source_profile=overlay`.

Среда: Python3.13.5, aiohttp3.14.5, yarl1.25.1, SQLite3.46.1, Node26.12.1. Исходники/entry points прочитаны до запуска. Изолированная test venv создана, поскольку aiohttp/yarl в среде отсутствовали; зависимости перечислены в `evidence/dependencies.log`. Scanner start/REST/WebSocket/server/Telegram/Bybit/proxy не запускались. Тестовый Python runner запрещает non-loopback connect/DNS, разрешает loopback fixtures; это не OS sandbox. Два suite subprocess — локальные Node regression и P3 corpus CLI.

Первый ручной test-tree пропустил `.cjs`: 501 tests, один missing-fixture failure. Это ошибка сборки аудиторского scratch, не scanner. Полный canonical runner затем заново собрал правильные 78 assets и дал 501 OK. Начальный лог сохранён отдельно, не замаскирован. Времена suite не измеряют scanner latency/SLA.

## Приоритеты по качеству торговых сигналов

### Q1 / P1. Единый event horizon: подтверждённая чувствительность, продуктовый контракт не выбран
`implementation/server.py:1096–1105` строит setup из latest minutes отдельно от latest 15s trigger; `:1181–1237` использует grace3s finalizer. `engine.py:182` ATR зависит от всей setup history, `:294–309` меняет через ATR distance/SL/RR. Equality guard `server.py:1130–1151` защищает от изменения snapshot во время расчёта, но **стабильный mixed horizon не запрещает**.

Свежий E2E заново показал: trigger close=45 345 000, setup max close=45 360 000 (+15s), одинаковые wave/local-line anchors и setup ID, но ATR/SL/RR отличаются. Paired both profiles: ATR 1.0457755102 vs1.0696122449; SL83.8431336735 vs83.8395581633; RR33.9234203 vs33.6480297. Большой RR — свойство старого synthetic fixture, не торговая оценка. Это возможность состояния, **не частота live, не доказанный убыток**; все inputs могут быть известны к decision D, поэтому не следует говорить «lookahead относительно now».

**Рекомендуемый контракт A:** raw bar close≤trigger T, конкретная revision usable≤decision D; D≥T. Затем заново считать все setup/ATR/zones/features на выбранном prefix. Альтернатива B — latest-known к D, но entry close T только reference, не исполнимая цена. Нужен выбор пользователя до patch. Ранний E2E текст «все inputs available≤T» не считать финальной спецификацией: поздний dual-clock report исправляет её, иначе штатная grace исключит сам trigger. Исторический OHLC не восстанавливает usable/revision stream.

### Q2 / P1. Отбор и задержка должны измеряться вместе
`engine.py:265–291` — fresh-cross последних двух closes; `server.py:1153–1169` coalesces queue по symbol, не по каждому immutable close. При backlog qualifying prefix может смениться до accepted evaluation. Убирать equality/pending/freshness guards ради числа сигналов нельзя.

Accounting **уже есть**: `scan_observation.py:32–69`, capacity4096/process-local, baseline начинается с первого observed latest prefix, eviction/restart и unknown ограничивают denominator. `accepted_current` — не число сделок/не market recall. Нужен independent per-close revision ledger и causal reference, а не проценты только по sent subset. Реальная частота пропусков/latency/overhead здесь не измерена. Per-close catch-up допустим для offline исследования, не исторической доставки входов.

### Q3 / P1. Волновая степень/опоры: сначала fidelity labels, потом фильтр
`engine.py:174–239` — шесть alternating pivots, simple impulse, CCI3/5, историческая зона; `:265–291` — recent local pivots и две последние однотипные опоры. Наличие local-five не доказывает вложенность mini-five именно в старшую пятую. Exact degree/anchors/confirmation надо независимо размечать по AV, не выводить из одного ASR.

В коде **есть старшая линия/P3** (`engine.py:312–335`, модуль ZIP `p3_assessment.py`), но это не обязательная последовательность двух fresh breaks/retest. В entry path нет отдельного retest state. Это расхождение формализации/неполнота доказательств, **не установленный универсальный дефект стратегии**. Не добавлять mandatory retest «от имени автора».

### Q4 / P2. Исполнимая цена и выход вместо красивого RR
`engine.py:307–312`: entry=прошлый close, target=points[4], stop=recent extreme ±0.15ATR; RR до издержек. Это не post-alert bid/ask/fill. MTF OHLC liquidity — advisory approximation, не footprint/cluster evidence и не veto вне зоны. Различия ATR (simple average в entry engine и Wilder RMA в MTF module) — разные заданные алгоритмы, не автоматически ошибка. Перед фильтрами нужна одна chronological ablation с реальными издержками, ambiguous intrabar order и независимыми setup clusters.

Defaults CCI20/pivots2/zone0.30ATR/max-entry1ATR/minRR1.5, 15s/7m не выдавать за active config или универсальные правила автора. Повышение RR может лишь урезать coverage. Первой strategy ablation после labels разумнее выбрать **точную convention опор/момента local cross**; retest — альтернативная отдельная гипотеза, не пакет улучшений.

## Operational safety, не predictive quality
**O1 / P1, заново воспроизведено:** SQL statement failure после mock transport result завершает единственный notifier; следующий row остаётся pending (`server.py:1623–1634`). `start():1641–1649` создаёт notifier один раз; health `:1661–1670` проверяет finalizer/worker, не notifier. Нужны явные notifier health/recovery boundaries, но нельзя продолжать отправку без durable claim через неисправную DB.

**O2 / P1, заново воспроизведено:** durable `delivery_attempts.outcome=sent` не используется projection `records():271–280`, которая читает optional journal и lifecycle. При final-state fault + observation no-op после restart UI/API даёт acceptance unknown при существующем durable sent evidence. Это потеря видимости ACK, не доказательство недоставленного сообщения. В случае отсутствия ACK evidence unknown корректен. ACK≠прочтение/сделка.

Original ZIP stale-entry risk **уже адресован overlay** OBSERVED_PREFIX gate (`stale_delivery.py:24–82`, `server.py:1512–1640`), frozen inputs/conditional claim/unknown-no-auto-retry сохранены. Не предлагать их как отсутствующие. Наблюдённый prefix не гарантирует неизвестный хвост или рыночный fill. Health/recovery patch отдельно согласовать, сохранив no-duplicate/no-catch-up contract.

## Сопоставление с Игорем Андреевым: предел доказательств
В этой сверке получен и прочитан **сохранённый displayed Russian transcript** видео https://www.youtube.com/watch?v=3ST1jeb3tI4 (0:01–9:35); это повторное чтение первичного сохранённого текста, **не новое AV-прослушивание**. Raw transcript не дублируется в этом deliverable; source SHA256 в manifest. Matrix в `SOURCE-EVIDENCE-REVIEW-RU.md` первоначально была document-only; эта сверка дополнительно проверила указанные ниже времена по самому saved transcript.

| Текстовый locator | Что поддерживает, чего не доказывает |
|---|---|
| [0:10–0:30](https://www.youtube.com/watch?v=3ST1jeb3tI4&t=10s) | 5м старшие пять /1м mini-five и две степени наклонных; не точные свечи/координаты/availability опор |
| [0:57–1:25](https://www.youtube.com/watch?v=3ST1jeb3tI4&t=57s) | В конкретном примере local break→«некий ретест»→старшая линия; не универсальная обязательность retest или точная entry convention |
| [1:45–2:16](https://www.youtube.com/watch?v=3ST1jeb3tI4&t=105s) | Район четвёртой/стопов/ликвидаций как цель; не точечная формула points[4]/minRR |
| [3:04–4:27](https://www.youtube.com/watch?v=3ST1jeb3tI4&t=184s), [7:13–7:52](https://www.youtube.com/watch?v=3ST1jeb3tI4&t=433s) | Cluster/price-level контекст; не эквивалент candle volume/MTF OHLC зоны |
| [8:38–9:26](https://www.youtube.com/watch?v=3ST1jeb3tI4&t=518s) | Сценарий закончился/пауза; не формальная state-machine/setup-id policy |

Название `fqloAOmIIVk` даёт пример30s/7m, этот transcript —1m/5m. Ни универсальные15s/7m, ни CCI20/RSI замена, ATR buffers, обязательный retest, TP-формула не установлены. Другие extracted тексты/описания без точных цитат не превращать в AV evidence. Полученный ранее clip≈0:48.922–1:14.846 не покрывает старший break1:18–1:25 и не был содержательно верифицирован. Полное соответствие стратегии **не подтверждено**; отсутствие подтверждения не равно запрету автора. Его слова о результатах не independent performance proof.

## Документальная сверка / стоп
Ранний общий AUDIT-REPORT (501 green) не отменяет поздний ACK fault delta; ранние packaging mismatches superseded свежей clean equality; ранний немонотонный `e2e_boundary.py` superseded controls-версией; строгий availability≤T superseded dual-clock contract. Не начинать очередной общий аудит или повтор той же synthetic матрицы без нового input.

Конечный validation plan — `VALIDATION-PLAN-RU.md`, продолжение — `HANDOFF-RU.md`. Нет изменений production/tests/canonical patch/rules/TTL/queue, PR/main/merge/deploy/live/торговли. Не проверены Windows installation/migration/rollback, physical disk/power faults, все races, реальные gaps/revisions, live incidence, author AV fidelity и profitability. Перечисленные прогоны доказательны в своих границах, не deployment approval.
