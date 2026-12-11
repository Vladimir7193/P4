# План валидации без lookahead

Статус 11.12.2026: план, **не проведённая рыночная оценка**. Реализация/новый data collection/live требуют отдельного согласования. Читать SIGNAL-QUALITY-ANALYSIS-2026-12-11-RU.md и существующие source/rules audits.

## Контракты и данные

Зафиксировать commit ZIP+overlay, rules, universe selection по состоянию на момент события, TF anchors, clock/grace, schema, algorithm SHA, policy latency/TTL и hash manifest. Не брать сегодняшний top-100 для всей истории (survivorship bias); при отсутствии исторического universe явно ограничить выводы фиксированной выборкой.

Три времени каждого input: exchange/bar timestamp, earliest logically available (right wing/close+grace), actual received/observed. При историческом OHLC последний пункт unknown. Закрытая историческая свеча сама по себе не доказывает, что процесс её получил вовремя. Не заполнять unknown нулём. Отделять actual frozen input replay от ideal OHLC prefix replay.

В sequential replay на момент T доступны только данные, полученные к T; история/MTF, pivots, zone invalidations и правила не пересчитывают прошлый event из будущего. Для Q1 проверять stop/target только по закрывшимся/реально поступившим данным к attempt, не по остатку той же свечи. Если оба уровня внутри одной OHLC свечи и порядок неизвестен — ambiguous, не выбирать выгодный исход. OHLC не дают исполнимую цену, spread/depth/fill неизвестны.

## Наборы и разметка

1. Инженерные synthetic positive/negative/boundaries: обе стороны, stale/no-session, missing/future/open, slow formula, evidence/global DB faults, reconnect/late trade, bursts/429/TTL, latest-prefix supersession. Это не market performance.
2. Source-conformance corpus: заранее выбранные положительные и отрицательные фрагменты с сохранённым контекстом. Два независимых annotator, ослеплённых к результату scanner/будущему исходу; фиксировать degree, anchors, available_at, trigger convention, отмену, disagreement/unknown. Точные авторские labels не выдумывать из стенограммы.
3. Chronological development / validation / untouched test. Границы дат и symbol universe фиксировать до подсчётов. Purge overlapping episodes на границах, embargo не короче max outcome horizon; требуемую левую warmup историю использовать только causal. Разные triggers одного setup и коррелированные пары кластеризовать, не выдавать за независимые сделки. Текущие 100 candidates не использовать для настройки/holdout.

## Метрики по отдельным уровням

| Уровень | Метрики / обязательный denominator |
|---|---|
| Source agreement | labels known/unknown/disputed, per-class confusion, precision/recall только на заранее валидных labels, inter-annotator agreement; все размеченные episodes, а не только triggers |
| Detection coverage Q2 | eligible closed-bar prefixes / evaluated / superseded / skipped, unique setup episodes, trigger coverage относительно exact sequential baseline; reason distribution |
| Notification Q1 | доля attempts с уже traversed stop/target, reference-age buckets, unknown actionability; denominator all attempts и отдельно accepted; не притворяться current fill |
| Timing Q3/Q5 | n/missing/censored + p50/p95/p99/max по каждому stage, event-loop lag, scan queue age/depth, enrichment duration, serialization/write time, TTL expiry/revoked/filtered/failed/unknown counts |
| Operational safety | task survival, no duplicate accepted attempt claim, evidence-failure continuity, logical retention и DB/WAL bytes, export stalls; all events включают off/expired/revoked |

Latency: bar close→detection не смешивать с setup confirmation delay; queue→attempt содержит enrichment/retries и не является чистой очередью. API acceptance не доставка/прочтение. Clock-negative deltas отдельно, timeout durations censored; percentiles только с n и периодом. На малом n p99 не рекламировать как стабильную оценку.

## Эксперименты и решения

- E0: исправленный test fixture отдельно от production code; original red воспроизводится, corrected diagnostic проходит, evidence fault доказан счётчиком/marker. Затем полный offline suite, invariance и clean patch apply. Не заменять эти gates narrow diagnostic.
- E1/Q1: current historical alerts против отдельной advisory actionability projection; unchanged event universe. Не удалять исторические entries. Критерии: truthful unknown, no hindsight, exact traversed counts, unchanged entry/SL/TP. Suppress policy оценивать отдельно.
- E2/Q2: deterministic 100-symbol virtual burst с задержками calculation на 0/5/15/30с; latest-only против bounded per-close research replay. Измерить skipped triggers, не «ускорять» за счёт unconfirmed pivots. Это будущий эксперимент, не выполненный benchmark.
- E3/Q3: cold/warm caches, 7м/native simultaneous closes, formula delay, SQLite slow/fault, retention/export, 429/timeout. Сравнить old ZIP/current observation/design на одинаковом input schedule. Заранее согласовать допустимые p95/p99, queue bound и resource budget для целевой машины; произвольный SLA не придумывать. Успех — измеренный operational budget без изменения торговых результатов/сетевого профиля.
- E4/Q4: same frozen episodes, open-time vs close-time line projection observationally; confusion against independent source labels. Не выбирать convention по PnL теста.
- E5: одна rule hypothesis за ablation, зафиксированные parameters/primary metric/minimum useful effect и допустимая потеря recall; thresholds только на development. Walk-forward secondary checks; final untouched test один раз. Отчёт всех tried variants, cluster/block bootstrap интервалы по дням/setup, не iid по коррелированным сигналам. Если данных мало — inconclusive, не победа.

PnL/комиссии/funding/slippage/исполнение — отдельный scope: пока нет пригодной модели исполнения, никакие TP-before-SL OHLC частоты не называть доходностью. Итоговый вывод возможен отрицательный: не менять gates, если эффект не подтверждён или неизвестность слишком велика.
