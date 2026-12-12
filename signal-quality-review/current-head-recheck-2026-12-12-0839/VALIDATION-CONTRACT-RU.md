# Предлагаемый контракт журнала и честного сравнения

Статус: проект требований, **не реализованный код и не доказанная доходность**. Объект: standalone HTML 0–1–2 на commit d9d780f. Требует отдельного согласования реализации. Не превращать инфраструктуру в новый торговый фильтр.

## 1. Минимальный append-only event envelope

Каждая запись: schemaVersion, runId/sessionId, monotonic sequence, eventId, parentCandidateId, type, codeCommit + artifact SHA-256, normalized settings + hash, universe/ranking snapshot + asOf. Секреты исключать whitelist-схемой, а не копировать весь localStorage с последующим удалением известных полей. Токены, chat ID и прокси-учётные данные не нужны.

Типы событий отдельно: universe_selected/excluded, candidate_detected/rejected, breakout, early_point2, retest_touched/confirmed/invalid/expired/gap, flow_snapshot, delivery_attempt/result, outcome, correction. Исправление — новая запись с supersedes, не изменение прежней строки. Delivery не считать исполнением; flow pass не считать сделкой; early не объединять с breakout.

Времена: exchange event time, local wall receive time, monotonic receive time, normalized exchange offset/uncertainty, bar open/close, detection, decision, delivery. Хранить правило доступности свечи и causal confirmation pivot, не только время нарисованного экстремума. При replay запрещено использовать сведения, полученные после simulated decision.

Данные: исходные OHLCV или стабильные content-addressed ссылки/хеши и диапазоны; сырые public trades/quotes с event+receive times, IDs, symbol/venue/category; начало/конец подписки, ACK/ошибки, reconnect/reset epoch, dropped/overflow/retention и причина. Сводной buy/sell дельты недостаточно для произвольного пересчёта. L1 не называть L2/кластером.

На каждую оценку: все проверенные параметры, значения метрик, reject reasonCodes (включая первый и остальные failing gates), requested interval, observed/retained bounds, data gaps, freshness/latency, available/pass отдельно. Missing/unknown != 0 и != false. Идентификатор epoch связывать с runId, поскольку Tape epoch локален экземпляру.

Хранение: bounded UI cache допустим отдельно; authoritative append-only export не должен удаляться при 300 записях. Явные dropped counters, успешное подтверждение записи, recoverability после перезапуска, схема redaction. Для зависших вкладок/clock jumps — отдельное событие. Перед реализацией выбрать безопасное хранилище и объём/ротацию с пользователем.

## 2. Три сопоставляемые политики

Заморозить исходную версию и один universe, период, TF, настройки, causal bar-availability и точные entry/SL/TP/expiry. Не подбирать новые gates на тестовом отрезке.

| Политика | Событие решения | Что нельзя считать её результатом |
|---|---|---|
| Baseline | Основной breakout, без заднего ожидания retest | Результат фильтра, полученный позже, не переносить на более раннюю цену |
| Retest | Отдельное causal подтверждение ретеста | Не исполнять по исходной breakout цене после ожидания |
| Full-flow | Явно выбранный момент (например retest-confirmed) + доступный полный локальный поток и согласованные gates | Не выбирать задним числом лучший pass; incomplete/нет подписки — отдельный missing cohort |

Сравнивать на одном общем исходном наборе кандидатов и дополнительно показывать matched subset с данными всех политик. Раздельно публиковать: долю сигналов, долю подписанного universe, warmup/missing/gap/late и реальные policy rejects. Нельзя объявлять отфильтрованные случаи убытками или исключать пропуски из знаменателя без объяснения. Full-flow требует записанного event+receive потока; свечной OHLCV сам по себе его не восстанавливает.

## 3. Исполнение, издержки, проверка

- Entry по первой исполнимой цене после decision + заранее выбранная latency; bid/ask по стороне, size-dependent slippage, tick/lot/minNotional, partial/no fills и funding при удержании. Fees maker/taker по фактическому tier или явно выбранному сценарию. Не считать mid-price бесплатным исполнением.
- Если TP и SL внутри одной свечи, нужен finer event replay; иначе заранее зафиксированная консервативная оценка или interval bounds, не выгодный порядок.
- Зафиксировать concurrent positions/exposure/risk и капитал, иначе портфельные drawdown/доходность несопоставимы. Дедупликация и overlapping events задаются заранее.
- Chronological train/validation/holdout; связанные сигналы/перекрывающиеся сделки не разносить произвольно между выборками. Параметры заморозить до holdout; после доработок нужен новый unseen период. Затем независимый paper-run.
- Метрики: net expectancy в R и деньгах, распределение net R, count/exposure, MAE/MFE, drawdown, coverage/missing, latency P50/P95/P99, uncertainty с учётом зависимости (например блоки по дням/инструментам). Win rate отдельно недостаточен.
- Отчёт об устойчивости по fees/slippage/latency и режимам, LONG/SHORT, символам/TF; не выбирать только выигравшие срезы. Небольшая выборка означает неопределённость, не улучшение.

## 4. Критерий готовности к рыночному тесту

Реплей одной записи восстанавливает решение и reasons из зафиксированных кода/настроек/данных; нет lookahead по pivots/bars/receive times; D1 regression остаётся fail-closed; missing и coverage считаются явно; секреты отсутствуют; все три политики используют одинаковый общий candidate ledger и честные разные времена/цены исполнения. Сейчас эти условия полностью не выполнены, поэтому численных выводов «фильтр улучшил стратегию» делать нельзя.
