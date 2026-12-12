# Узкий следующий эксперимент: delivery-price / cost sensitivity

12.12.2026; исходный HEAD `c82b673f916bab066e2db37a25158f2e3cf03346`.
План сохранён до запуска `probe_delivery_economics.py`. Имя рабочей папки историческое: новый ledger harness НЕ создаётся.

## Вопрос

Может ли существующий delivery safety gate разрешить кодовый сигнал, когда цена ещё между frozen SL/TP, но gross RR при новой цене или net RR после условных costs ниже уже существующего min_rr=1.5? Это проверка достаточности guard, не рыночной частоты и не полезности фильтра.

## Зафиксированный дизайн

- Original ZIP SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`; candidate `aba4bf9d8f3498e10ca18ffa27ab7062b2e17419eda8cf0ef347b5631a04fe4c`.
- 4 synthetic fixtures из существующего `test_engine_release.complete_market`: long/short × normal/midnight. Настоящие aggregate→setup_7m→entry_15s, DEFAULT_RULES без ослабления. Это специально сконструированные positives, не выборка рынка. Импорт fixture из тестов кандидата, не stub detector.
- Original engine получает те же candles/setup rules в своём процессе запуска скрипта; сравниваются исходные signal fields без нового trigger_evidence. Это локальная проверка 4 snapshots, не повтор большой invariance suite и не paired native Scanner replay.
- Условные post-trigger CLOSED OHLC: непрерывный линейный путь от entry в сторону target на 0%,10%,25%,50%,75% исходного reward; без SL/TP touches. Проверки в 15s,60s,90s и90s+1ms; trigger bar сохранён. Candles не выдаются за quotes или exchange recording.
- На каждой цене per-leg friction c=0,5,10bps (иллюстративная комиссия/издержка на каждый из двух исполненных notional; НЕ фактический тариф Bybit). `netReward=sign*(TP-fill)-c*(fill+TP)`, `netRisk=sign*(fill-SL)+c*(fill+SL)`. Gross/net RR — сценарии исполнения, не PnL. Spread/adverse entry movement моделируется ценовым сдвигом; всё это не observed fill.
- Вызвать настоящий candidate `stale_delivery.check`, не сетевой notifier. Сначала зафиксировать статус; затем независимо вычислить RR. Frozen SL/TP не передвигать ради pass.

## Контроли и критерии

Все4 engine positives должны существовать; original/candidate должны совпасть по старым полям. При неизменной цене без costs RR равен detector RR. Для каждого fixture ожидается хотя бы один сценарий ELIGIBLE_OBSERVED_PREFIX с RR<1.5, при90s+1ms — EXPIRED, отдельные stop/target touches — revoked. Два запуска должны дать byte-identical JSON. Input trees проверяются hash до/после. Socket connect/connect_ex/DNS запрещены внутри probe (Python-level, не OS isolation).

Если контроли не проходят — не маскировать failure как результат. Ожидаемый witness докажет только отсутствие данного экономического veto в delivery-only helper. Он НЕ докажет misleading UI (UI уже честно говорит past close), реальную отправку Telegram, false positive rate, PnL, оптимальность90s или необходимость конкретного порога. Native queue/availability ledger G1–G5 из предыдущего плана остаётся невыполненным без recording.
