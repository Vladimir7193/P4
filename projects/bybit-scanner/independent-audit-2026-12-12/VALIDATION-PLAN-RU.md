# План проверки улучшений, не разрешение менять код

## 0. Зафиксировать продукт и source of truth
Получить подтверждение реально запущенного ZIP/commit и **sanitized effective config** (без token/chat/proxy/password), активные rules, timezone/7m anchoring, отдельность manual candidates/baseline. Сохранить code/rules/run hashes. Выбрать A=raw closes≤T, usable revisions≤D либо B=latest-known≤D с reference T. Рекомендация — A для воспроизводимого event-time анализа; lift неизвестен. Назначить допустимую потерю coverage/latency и минимальный полезный эффект **до результата**, не выдумывать SLA за пользователя.

## 1. Узкий reliability patch после отдельного согласия
O1/O2 из REPORT: notifier health + DB-failure recovery; projection durable ACK отдельно от lifecycle. Acceptance: injected failure до/после claim, outcome/final-state, cancellation/restart/recovery, accepted+revoked, 429→unknown, optional journal failure. Ни ambiguous sending→pending, ни automatic retry unknown, ни обход TTL/final gate недопустимы. Следующий безопасный row продвигается только после DB recovery. Затем full/focused/invariance и clean patch equality, packaging/migration/rollback. Нынешние шесть characterization tests должны быть дополнены desired-behavior tests, а не называться исправлением.

## 2. Минимальный записывающий shadow/recorded replay (отдельное разрешение)
До изменения стратегии — bounded append-only raw revision ledger **до coalescing queue**: symbol/TF/open/close, revision hash, received/validated/usable_at, ingress_seq, stream generation, source/recovery reason, UTC↔monotonic clock mapping/jumps. Записывать drop/error/retention counters, independent close denominator и правила выгрузки. Не восстанавливать usable_at как close+grace. Collector failure не меняет торговые gates. Не отправлять historical catch-up alerts. Сбор лишь после разрешения; эта работа его не выполняла.

На одном immutable knowledge snapshot D сравнить current/A/B с раздельными caches и полным перерасчётом features. Для каждого close: input hash, max dependency close/usable, anchors/confirmation, setup ID, eligibility/reject reason, entry-reference/SL/RR, computation/persist/delivery этапы. Gaps/revision loss/clock ambiguity → censored/unknown, не no-signal. Считать eligibility flips, SL/RR deltas, accepted code-reference recall, superseded/discarded/evicted/unknown и p50/p95/p99/worst delay вместе. Отдельно measure CPU/loop-lag/storage overhead ON/OFF на заранее заданных symbol counts/burst/reconnect/correction workloads. Не выбирать только sent signals.

Acceptance-инварианты: нет future revisions; replay того же ledger даёт те же hashes/results; каждый close accounted либо explicit unknown; нет смешения generations; guards сохранены; нет network delivery; расходы bounded, observer не меняет eligibility. Превышение overhead/drop budget — stop/unknown, не замалчивание. Synthetic 15-case boundary — regression контроль, не estimate frequency.

## 3. Авторские labels без hindsight
Pilot: 10–20 заранее выбранных **непрерывных** episodes, все positive/negative/ambiguous внутри них; не cherry-picked победы. Original audio+chart, exact URL/time, symbol/date/venue, TF/degree, две точные опоры, earliest confirmation/availability, cross/retest convention, entry/cancel/SL/target и завершение setup. Два независимых разметчика без scanner output и будущего trade outcome, disagreements/unknown отдельно. Сначала AV0:10–1:35 и1:45–2:16 в `3ST1jeb3tI4`; затем новые unseen episodes. Один пример не универсальный rulebook. Freeze labels до сравнения frozen scanner anchors. Отдельно author fidelity precision/recall и code-reference coverage.

## 4. Одна торговая ablation
После контрактов/labels выбрать **одно**: source-backed anchor/degree/line projection convention; либо точно заданный retest-state; либо oscillator hypothesis. Не менять одновременно CCI, RR, TF, zone и MTF/P3. Baseline и variant — одинаковый point-in-time universe/knowledge ledger/издержки. Обычный candle volume не подменяет footprint. Если footprint данных нет, контекст остаётся unknown, не обучающий ground truth.

Хронологически development→validation→untouched holdout. Purge/embargo не меньше перекрывающегося label/position horizon; параметры/ablation/decision threshold фиксируются до holdout. Universe включает delisted/new instruments и режимы/outages без survivor bias. Нужны 15s inputs и native minute/HTF с availability; из1m OHLC нельзя честно восстановить15s path.

Trade entry — post-latency executable bid/ask/fill model, не прошлый close. Fees/spread/slippage/funding/liquidity; одинаковые repeat-entry/setup lifecycle; SL/TP within same OHLC без пути → ambiguous, не выгодный порядок. Отчёт gross/netR, expectancy/drawdown/MAE/MFE/turnover, coverage/opportunity cost, independent setup counts и confidence intervals clustered по setup/symbol/day. Отрицательный/неопределённый результат сохранять. Только при preregistered benefit без недопустимого coverage/latency ущерба — отдельное решение о runtime patch/deploy; прибыльность не обещается.

## Стоп-условие текущего аудита
Следующий meaningful этап заблокирован отсутствием активной сборки/config, выбранного time contract, реального usable/revision stream и AV labels. Повтор 501 теста/того же synthetic witness не заменит эти inputs. Аудит закончен; ждать решения/данных, не расширять работу автоматически.
