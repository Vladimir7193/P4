# Как улучшать качество сигналов: приоритеты и проверяемый контракт

12.12.2026. Новый ограниченный этап. **Scanner не исправлялся и не переобучался; доказанного роста winrate/precision/PnL нет.** Изменены только отдельные research/docs файлы. Ранний checkpoint — commit `cbc89419aa383b93252074b9c2a5dfa6b669faf0`.

## Короткий ответ

Сначала сделать сигналы **воспроизводимыми по одним и тем же доступным данным и честно привязанными ко времени**, затем проверять соответствие локальных волн/опор и только после этого — новые фильтры. Просто увеличить minRR, включить обязательный retest или заменить CCI на RSI сейчас не обосновано: можно уменьшить число уведомлений, не повысив качество отбора.

## Ранжированные рекомендации

| Приоритет | Что установлено и почему важно | Предлагаемое действие | Как проверить / статус прежней работы |
|---|---|---|---|
| **1. Единый временной смысл расчёта** | Предыдущий реальный offline E2E уже показал новую 7м ATR-версию со старым 15с trigger. Формулы SL/RR могут зависеть от processing order при неизменных wave anchors. Это доказательство возможности на synthetic inputs, не частоты live и не убытка | Выбрать продуктовый контракт: **A)** вся рыночная история до trigger close T, вычисленная из версий данных, реально доступных к decision D; либо **B)** latest-known к D, где T — прошлый reference, не исполнимая entry. Не отправлять historical catch-up как новый вход | До production patch — paired shadow baseline/A/B на одном записанном universe, без отправки. Считать eligibility flips, SL/RR deltas, coverage и delay. Новый прототип ниже проверяет только выбор версий; предыдущий E2E не повторён |
| **2. Полнота отбора вместе с задержкой** | Очередь coalesces по symbol, fresh cross проверяется только на последних двух closed bars; equality guard правильно отбрасывает устаревший расчёт. Временное событие промежуточного prefix может не попасть в accepted. Реальная доля неизвестна | Независимый append-only журнал всех closes/revisions до очереди + offline per-close reference. Не убирать guard и не включать replay-доставку | Доля accepted prefixes и recall относительно code-reference, latency/censoring/unknown вместе; отдельно source gaps/telemetry eviction. Process-local accounting **уже есть**, заново добавлять его как отсутствующее неверно. Нагрузочная preregistration уже в READ-ONLY-REVALIDATION… §4 |
| **3. Точность волн/опор, затем один entry-фильтр** | Сохранённый первичный displayed transcript примера автора описывает mini-five внутри старшей пятой, local breakout/retest/старшую линию. Код берёт recent pivots и последние две опоры; отдельного retest state в этом entry path нет. Это не доказанный универсальный дефект стратегии | Сначала независимо разметить degree/anchors/entry/cancel и сравнить frozen scanner anchors. Затем выбрать **одно** правило (например конкретную retest convention) как гипотезу, не «обязательный закон автора» | Pilot всех episodes непрерывных заранее выбранных отрезков, включая отрицательные/неясные; две независимые разметки без scanner output/будущего исхода. Точные anchors нельзя извлечь из одного ASR. P3 содержит старшую линию/state beyond — утверждать, что её вообще нет, неверно |
| **4. Исполнимая цена и exit-контекст** | Entry сейчас — close trigger candle, не executable fill. Цель points[4] и OHLC MTF liquidity не тождественны discretionary cluster/price-level решениям автора | Разделить code-entry, delivered alert и моделируемый trade. Для порядка входа/SL/TP — post-latency bid/ask/trades; footprint-фильтр только при наличии соответствующих данных | Chronological development→validation→untouched holdout; fees/spread/slippage/funding, ambiguous intrabar ordering, MAE/MFE/netR/coverage и uncertainty по независимым setup clusters. Не подменять footprint обычным candle volume |

**Уже адресованное не предлагать заново:** overlay содержит stale stop/target gates, observation metadata, frozen inputs и prefix accounting. Они не гарантируют market fill, полную coverage или отсутствие ACK/DB fault gaps. Отдельный `results/ack-fault-review-2026-12-12/REPORT-RU.md` описывает прежние delivery findings; их не исправляли в этой сессии. Общий аудит и suite не повторялись.

## Новый результат: два времени вместо одного

Нужно различать:
- **T — event cutoff:** какие рыночные бары включены в расчёт (по close, не open);
- **D — decision / knowledge cutoff:** какие версии этих баров к этому моменту реально попали в usable cache после validation/reconcile;
- **usable_at + ingress_seq:** фактическая локальная доступность конкретной версии, не exchange event timestamp и не вычисленное `bar.close + grace`;
- **generation:** stream/recovery boundary; запрет незаметно смешивать поколения.

Для **event-time arm A**: raw candle close ≤ T, версия usable_at ≤ D. Для **decision-time arm B**: raw candle close ≤ D, версия usable_at ≤ D. Во всех arms D не раньше T. Отдельный более строгий договор «setup уже известен в T» возможен, но это другой продукт и иная coverage; он не реализован этим прототипом.

**Почему не `usable_at ≤ T` для всех inputs:** сама 15с trigger candle становится usable после своего close, например из-за штатного finalizer grace. Запрет всей информации после T ошибочно исключил бы и её. При этом включение 7м свечи, закрывшейся позже T, — иной рыночный горизонт, даже если к D всё уже известно. Нельзя называть его lookahead относительно D, но нельзя выдавать результат за расчёт с общей рыночной отсечкой T.

Late correction старого бара должна попасть только в решения после её usable_at; текущим исправленным OHLC нельзя переписать историю прошлых decisions. `setup.confirmed_at` одной pivot-структуры не заменяет horizon всех ATR/zone/indicator dependencies. После выбора raw prefix необходимо **заново** вычислить aggregate7m, pivots, ATR, zones, P3 и остальные используемые features без общего mutable cache между arms. Старое setup + усечённый ATR недостаточно.

### Что написано и действительно запущено

- `shadow_contract.py`: отдельный pure selection oracle immutable candle revisions, deterministic as-of ordering, generation isolation и tri-state bounds audit. **Не импортирован в Scanner, не strategy engine, не production-ready collector.** Hash только frozen identity, не доказательство полноты ledger.
- `test_shadow_contract.py`: **15 новых tests OK**, py_compile OK. Проверены grace, future setup close, late correction, same-timestamp revisions, unknown availability, generation/symbol isolation, cutoff boundaries и conflicts. Это тесты нового research oracle, не full scanner suite и не доказательство исправления или прибыльности.
- `audit_saved_witness.py`: read-only перерасчёт bounds из **прежнего** `session-2026-12-12-e2e/e2e-controls-result.json`: 15 cases, 9 сохранённых signals, у 8 setup close > trigger close. Это **не 8/9 рыночных сигналов**: synthetic матрица намеренно построена вокруг boundary. Для всех 9 полная decision-time admissibility остаётся unknown без per-revision usable_at ledger. У одного preexisting signal старый setup не нарушает event bound; наличие позднего evaluation не должно переписывать frozen record.

Воспроизведение из корня репозитория (Python standard library):

```
cd projects/bybit-scanner/session-2026-12-12-contract
python -m unittest -v
python audit_saved_witness.py --evidence ../session-2026-12-12-e2e/e2e-controls-result.json --output /tmp/witness-audit.json
```

## Минимальная спецификация будущего shadow, не разрешение запуска

Журналировать raw revision identity/hash, symbol, TF/open/close, received/validated/usable UTC + monotonic duration, ingress_seq, generation, source/recovery/revision reason; полную историю правил и code hashes. Не восстанавливать missing usable_at из timestamps OHLC. На границе observer нужен bounded async append-only writer с drop/error counters и независимым close denominator; collector failure не должен менять торговые gates. Clock mapping/jumps и неполная история → unknown, а не тихое исправление времени.

На каждом заранее определённом close сравнивать одинаковый immutable knowledge snapshot D: production baseline vs A vs B; сохранять complete prefix hash, max dependency close/usable, chosen anchors и их confirmation/availability, eligibility/reason/SL/RR. arm caches раздельны. Если история/revisions incomplete, результат censored/unknown. Все existing freshness/stale/pending/equality guards сохраняются. Без новых runtime hooks эта сессия **не измерила** latency/overhead/loss и не доказала causal coverage.

Сначала pre-register один bounded offline recorded-stream workload и acceptance-инварианты (нет future revisions; повторный replay тот же hash/result; каждый close accounted/unknown; no network/no alerts). Лишь затем отдельное разрешение на collector/production patch. Порог приемлемой задержки/потерь пользователь выбирает до результата. Контракт может изменить число сигналов, и бесплатного улучшения не обещает.

## Сопоставление с доступным авторским материалом

Повторно прочитаны `RULE-VERIFICATION-STAGE1-2026-12-12-RU.md`, source matrix и поздний partial-media checkpoint. Свежий web extraction исходного https://www.youtube.com/watch?v=3ST1jeb3tI4 дал metadata/описание: 1м/5м, основная five-wave и локальные mini-waves. Страница помечена Auto-dubbed и содержит error marker; **полной новой AV-проверки нет**. Описание подтверждает тематику, не anchors/обязательный retest. Ранее сохранённый clip 48.922–74.846с частичный и сам по себе не завершает verification; повторно скачивать его здесь не стали. Секреты proxy не извлекались.

Source questions перед фильтрами: точные две опоры/degree и время их подтверждения; вход local cross/retest/старшая line; что завершает setup и разрешает новый вход. Слова автора о профите не independent performance evidence. Универсальные CCI20/ATR/RR/15с/7м числа не установлены. Runtime версия/санитизированные active rules пользователя пока неизвестны; их надо сверить перед практическим изменением.

## Что делать дальше простыми словами

**Рекомендую сначала выбрать A: расчёт на рыночных данных не позднее закрытия сигнальной 15с свечи, но только из версий, реально доступных к моменту решения.** Это понятнее для воспроизводимого анализа сигналов; это рекомендация продукта, не доказанный торговый lift. Затем отдельно одобрить маленький shadow-сбор/recorded replay и измерить, сколько eligibility/SL/RR реально расходится с baseline. Не менять фильтры и не включать исторические входы в уведомления. Если пользователь предпочитает «самую свежую картину сейчас» (B), обозначать время решения и прошлый close как reference; пригодность входа всё равно оценивать отдельно.

После инженерной сверки — independent anchors/entry labels → одна preregistered strategy ablation → нетронутый historical holdout. До этого на вопрос «насколько станет прибыльнее» честный ответ: **неизвестно**.
