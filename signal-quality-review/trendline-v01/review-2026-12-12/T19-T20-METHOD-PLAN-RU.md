# Предложение следующего шага T19–T20 — НЕ реализация и НЕ принятие

Основа: original TEST-PROTOCOL и authorization G1–G3. Проверенный code HEAD `73853e11d81652b70378f8490fd808cdd4d3d90c`. Протокол требует dependency-aware uncertainty и предупреждает об OHLC excursions, но не выбирает estimator/block length/min-block threshold либо точную proxy/bounds convention. Текущее поручение требует при такой неопределённости предложить план и STOP. Поэтому ниже **предложение для отдельного согласования**, не уже разрешённая новая методика и не численный результат.

## 1. Сначала source provenance и T19

1. Утвердить различение signal-source и attempt/decision-source для unfilled; выбрать source hash projection при open-time моделировании (полный OHLC либо только доступный open/время). Предпочтение: явно хранить оба reference, attempt-open projection не содержит будущих h/l/c. No-next → null+missing; invalid-plan на signal → signal-source, без фиктивного attempt.
2. Узкая engineering repair без изменения signal/execution decision policy. Сохранить entry*=null для unfilled, signalIndex для pairing. При смене schema/identity — явная version separation, не silent import старого ledger.
3. Заморозить маленькие ручные native lifecycle таблицы: confirmation-bar crossover, p2 replacement, context replacement, above-without-crossover, expiry, p0/p2 breach, gap, native plan reject, no-B. Для каждой: exact p0/p1/p2/confirmed, candidate version, terminal/index/reason, signal/fill outcome association. Не получать expected values только из observer/executeTrade, иначе oracle circular.
4. Повторить G1/G2, новые source/pairing/lifecycle tests; проверить exact HTML/module hashes. Если fail — STOP. Закрытие T19 возможно только в согласованном finite synthetic scope; отсутствие full native pre-horizontal reject ledger остаётся явно обозначенным, либо отдельно согласовать его instrumentation.

## 2. Предлагаемый OHLC excursion контракт

Предлагается **bar-based proxy interval, НЕ exact intratrade MAE/MFE**. Считать per unit относительно adverse entryFill, нормировать на положительный risk=entryFill−SL. Для LONG adverse excursion magnitude=max(0,entryFill−minPrice)/risk, favorable=max(0,maxPrice−entryFill)/risk. Fees в excursion не включать, costs уже в entryFill; отдельно сохранить raw-price units и convention.

- Все полностью наблюдённые holding bars до terminal bar включать.
- Timeout на close80: включать terminal bar полностью, поскольку позиция держится до close.
- Stop/target terminal: публиковать lower/upper bounds с явной ambiguity reason. Lower содержит только гарантированно доступные extrema до exit (entry/open и raw exit, плюс предыдущие полные бары); upper дополнительно использует полный exit-bar low/high. Проверить корректность bounds для stop-gap/target-gap и both-hit: не считать экстремум после gap-exit гарантированно пережитым.
- Missing/unknown/censored: **не завершённая сделочная MAE/MFE**; terminal metrics null+reason. При необходимости отдельно named observed-prefix bounds, не смешивать с resolved metric.
- Missing required data → null+reason или fail-closed, не 0. Настоящий нулевой excursion допустим только когда это следует из выбранной bound формулы.
- Fixtures с одинаковыми OHLC и разным возможным intrabar order должны показывать невозможность exact excursion; entry/later exit, both-hit, gap, timeout, unknown и censored покрыть вручную.

До реализации требуется согласовать именно эти определения и проверить математическую корректность lower bound для каждого terminal reason. Не объявлять full exit-bar extrema точным движением внутри сделки.

## 3. Предлагаемый dependency-aware uncertainty контракт

Не считать signals/overlapping R независимыми наблюдениями. Предлагается единица resampling: **общие временные blocks, синхронные для всех символов/TF и arms**, чтобы не разрушать cross-sectional correlation и pairing. Инструменты не ресемплировать независимо по умолчанию. Оцениваем event-weighted mean resolved netR и paired mean difference только both-resolved; coverage/missing публиковать отдельно. Это условная описательная цель, не portfolio return и не оценка неизвестных исходов.

Перед любым market/holdout run отдельно заморозить:

- target population и estimand (event-weighted либо block-weighted — не смешивать);
- block duration минимум покрывающий maximum context/setup+holding dependency horizon на всех TF; из одного только holding=80 его выводить нельзя;
- policy сигналов/горизонтов на границах: purge или embargo между оставшимися blocks, без повторного создания trades по stitched OHLC;
- тип bootstrap и число repetitions/seed (предложение: resample заранее сформированных достаточных independent blocks, 2000 repetitions, seed фиксирован до данных), confidence level (предложение 95% percentile);
- минимальное число эффективных blocks (предложение 20; это консервативный engineering threshold, НЕ гарантия валидности), обработку empty/degenerate replicates и честный refusal/null при недостатке данных;
- известные пределы stationarity/long-range dependence и sensitivity к заранее выбранным block durations. Выбор длины после holdout запрещён.

Синтетические tests могут подтвердить deterministic seed, сохранение paired groups, no independent-event resampling, cross-symbol block alignment, refusal при малом числе blocks/unknown metrics и boundary purge. Они **не доказывают coverage 95% на реальном рынке**. До выбора universe/TF/периода невозможно ответственно назначить final block duration, поэтому сейчас метод не реализован и не используется.

## 4. Stop/go и продолжение

После согласования допускается только synthetic implementation/testing названной методики в оставшемся бюджете отдельной сессии. Публиковать exact code/documentation heads, hashes, stdout, residual matrix. Полный G2 нельзя получить переименованием null в zero или новым summary label.

G3 по-прежнему запрещён до frozen dataset/universe/config/costs/availability/split/purge/untouched holdout. Этот план не создаёт такой dataset, не разрешает market fetch, оптимизацию, UI/live, Entry/Telegram или торговлю. G2 технический pass не является прибыльностью/улучшением сигналов/соответствием полной авторской стратегии.
