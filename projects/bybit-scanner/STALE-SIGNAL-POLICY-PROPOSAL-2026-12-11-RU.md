# Защита LONG/SHORT от устаревания — проект для согласования

**Статус: ПРЕДЛОЖЕНИЕ, не реализовано и не разрешение на изменение продукта.** 11.12.2026.

Проверенный вход: `Vladimir7193/P4`, ветка `tasklet/event-semantics-latency-2026-12-11`, HEAD **`05bd7e8b193cc8f7d87ff83ba1a3fbee56f215ed`**. Все ссылки/номера строк ниже относятся к нему. Анализ read-only, без запуска scanner, тестов или внешнего рынка. Production, настройки, queue, TTL, retries и GitHub не менялись.

## 1. Что подтверждено исходниками

Пути ниже относительно `projects/bybit-scanner/`.

| Факт | Источник на входном HEAD |
|---|---|
| Entry = close последней закрытой 15с свечи; `time=bar_time+15000`; это не цена исполнения | `implementation/engine.py:251–356`, `event_contract.py:25–38` |
| LONG stop ниже min(setup extreme, минимум последних до 30 свечей непрерывного suffix) на ATR×stop_atr; SHORT зеркально. Target = setup.points[4].p. Проверяются положительные risk/reward и min_rr | `engine.py:309–323` |
| До расчета: scan_enabled, ready, history/candle_pending, synchronized; minute age 0..90с, latest 15с close age 0..20с, allowed_from boundary | `server.py:991–1024,1091–1110` |
| Изменившиеся после to_thread minutes/seconds/rules/boundary или удаление symbol отбрасывают результат и назначают повторный проход | `server.py:1114–1137` |
| Сохраняется каждый baseline candidate; P3 отдельно задаёт доставку; DB UNIQUE(symbol,setup_id), INSERT OR IGNORE | `server.py:1032–1051`, схема `server.py:106–115` |
| Notifier: pending FIFO; 90с от trigger close, Telegram enable, P3; после enrichment проверяются pending, scan enable, Telegram enable, TTL и P3 | `server.py:1495–1532` |
| Именно baseline notifier не повторяет весь evaluate guard набор перед отправкой: отсутствие явного synchronized/latest minute/latest seconds/ready/history_pending gate не следует путать с ручными кандидатами, у которых проверки другие | `server.py:1435–1488` против `1495–1552` |
| Late correction/reset может revoke pending; in-flight помечается, после ответа сохраняется sent_revoked/unknown_revoked, запрос не «отменён задним числом» | `server.py:433–468,578–596,1553–1557` |
| actionability вызывается после установки sending; считает только наблюдавшиеся закрытые post-trigger OHLC. Не gate, не durable state; нет касания → null, а не доказанное false | `server.py:1549–1552`; `scan_observation.py:94–111` |
| Telegram 429 → pending + retry_after; явный reject → failed; timeout/transport → unknown без auto retry; sending после рестарта → unknown | `server.py:143,1255–1299` |
| Durable ACK имеет приоритет в API projection; ACK не доказательство доставки/прочтения | `server.py:256–265`; `event_contract.py:61–66` |

[Исходники на фиксированном HEAD](https://github.com/Vladimir7193/P4/tree/05bd7e8b193cc8f7d87ff83ba1a3fbee56f215ed/projects/bybit-scanner/implementation).

Stage1 — отдельное старое свидетельство: 18 deterministic тестов, 6 bounded synthetic runs; не market recall/SLA, не реализация этих правил. [Отчет](https://github.com/Vladimir7193/P4/blob/05bd7e8b193cc8f7d87ff83ba1a3fbee56f215ed/projects/bybit-scanner/results/offline-stage1-2026-12-11/REPORT-RU.md). Полный путь начинается с `projects/bybit-scanner/results/`, а не с root `results/`.

## 2. Граница нового поведения

Предлагается **delivery gate для `baseline_code_entry`**, а не изменение entry detector, стопа, цели, P3, наклонных, pivot wings, historical labels или порядка очереди. Невалидированный для доставки baseline event остаётся в истории. `manual_candidate` не имеет entry/SL/TP; эти правила на него не переносятся.

Предлагаемая версия `stale-delivery-v1`; хранить отдельно от `rules_hash` текущего detector. До согласования ни версия, ни статусы не существуют в production.

### Главное решение об unknown — два честных контракта

**Рекомендованный первый реализуемый вариант: OBSERVED_PREFIX.** Запрещать отправку при наблюдавшемся stop/target, разрыве/неполноте закрытой post-trigger истории, невалидном/несвежем текущем состоянии. Разрешение называется `ELIGIBLE_OBSERVED_PREFIX`, **не** «актуальная/исполнимая сделка». Оно доказывает только отсутствие выявленного invalidator в проверенном локальном окне, с явным `tail_unknown`. Обычная открытая 15с свеча сама по себе не полный OHLC, и её отсутствие среди закрытых не должно ложно называться gap.

**Если требуется буквально «не пропущено ни одного касания до проверки»: STRICT_COVERAGE.** Любой недоказанный интервал от trigger-close до snapshot-check, включая хвост открытой свечи, блокирует отправку (`HELD_UNKNOWN`). Существующих закрытых 15с OHLC и latest market observation для этого недостаточно. Нужен отдельно спроектированный доказательный источник/coverage watermark; даже поток trades без доказанной полноты не равен такому доказательству. Такой режим может блокировать почти все отправки. Его нельзя обещать как готовую небольшую правку и нельзя незаметно заменить OBSERVED_PREFIX.

В обоих режимах остаётся интервал snapshot→HTTP→API ACK: движение рынка в нём невозможно исключить конечной локальной проверкой. Это защита **по наблюдениям на время проверки**, не гарантия на время получения человеком. Она не гарантирует будущую доходность, сохранение R/R или исполнение по E/S/T.

**На согласование:** принять ли ограниченный OBSERVED_PREFIX или требовать строгую неизвестность → блокировка и отдельное проектирование. Без выбора контракт доставки не считается согласованным.

## 3. Замороженные значения и формулы

Для события: `t0=payload.time` (UTC ms, close trigger свечи), `E=entry`, `S=stop`, `T=target`, `d=+1` LONG / `−1` SHORT. Значения конечны, положительны и соответствуют `d*(E−S)>0`, `d*(T−E)>0`; иначе `REVOKED_INVALID_PAYLOAD`. Не пересчитывать их по более позднему setup/ATR и не заменять E текущей ценой. T — именно единственная заявленная цель frozen события, в текущем detector цель волны 4 (`setup.points[4].p`), а не придуманная TP1/лестница целей. Если будущая схема введёт несколько targets, выбор «первой» цели требует новой версии политики; сейчас подменять T нельзя.

Для закрытой свечи `c=[c.t,c.t+15000)` использовать её диапазон только если **`c.t >= t0`** и `c.t+15000 <= G`, где G — corrected now синхронного gate snapshot. Trigger свеча открыта в `t0−15000`: её ранние high/low до entry не являются post-entry касаниями. Цена E на самом t0 проверяется формулами геометрии выше. Некорректная свеча (NaN/inf, high<low, open/close вне диапазона, неверный timestamp) означает unknown/invalid data, а не отсутствие касания.

| Сторона | stop_seen(c) | target_seen(c) |
|---|---|---|
| LONG | `c.low <= S` | `c.high >= T` |
| SHORT | `c.high >= S` | `c.low <= T` |

Равенство — касание. Не добавлять скрытый epsilon/ATR-buffer: сравнивать в единой ценовой системе исходного инструмента. Если будет выбран tick quantization, его направление/источник и boundary tests согласовать отдельно; нельзя округлением убирать реальное касание.

`stop_seen = OR(stop_seen(c))`, `target_seen = OR(target_seen(c))` по валидным наблюдениям. Любое достоверное post-trigger наблюдение trade/partial OHLC, уже имеющееся в памяти и с установленной временной принадлежностью `>=t0`, также может дать **положительный veto**. Отсутствие таких trades/partial экстремумов не является отрицательным доказательством. Current building candle с c.t=t0 может дать положительный veto, если её данные принадлежат только post-trigger интервалу; несвоевременная/некаузальная latest observation не годится. Новые рыночные запросы не предлагаются.

Если позднее после t0 цена вернулась между S/T, ранее зафиксированный veto **не исчезает**. Даже если более ранний gap не позволяет установить первое событие, доказанного последующего касания достаточно для no-send; не утверждать, что оно было первым.

## 4. Порядок внутри свечи и outcomes

- Stop и target в одной post-trigger OHLC → `BOTH_TOUCHED_ORDER_UNKNOWN`, reasons содержат оба касания. **Не выбирать stop-first/target-first**, не использовать цвет/close свечи как порядок, не считать PnL/win/loss.
- Только stop → `REVOKED_STOP_OBSERVED`; только target → `REVOKED_TARGET_OBSERVED`.
- Stop и target в разных упорядоченных неперекрывающихся свечах: можно указать более ранний **наблюдавшийся** бар; это не доказывает first fill. При full-window completeness можно говорить о первом наблюдавшемся crossing-баре, не о сделке.
- На границах/совпадающих exchange timestamps без строгого порядка сохранять `order_unknown`. Exact tick order пригоден только при доказанном source ordering; не выводить его из порядка получения сообщений.
- Указанные статусы означают непригодность **поздней отправки старого entry**, а не исполненный SL/TP пользователя.

## 5. Coverage, freshness, gaps

`C` — последний retained закрытый 15с close, доступный snapshot; ожидаемые post-trigger полные бары — все сеточные `c.t=t0+k*15000`, для которых `c.t+15000 <= C`. Если C=t0, таких баров ноль; это пустой закрытый prefix, а не доказанная актуальность всего интервала до G.

Проверить уникальность/строгую сетку/отсутствие пропусков **от t0**, не только непрерывность последних двух баров. Retention truncation, gap, неизвестная исходная generation/boundary, неразрешенная correction/repair → неполнота. Не доказывать отсутствие касаний по одному latest close, по минутному OHLC, forward-fill или суффиксу после gap. Minute OHLC может доказать положительное касание только если весь его интервал post-trigger; касание в частично перекрывающей trigger минуте временно неоднозначно.

Для OBSERVED_PREFIX предлагаем повторять перед каждой попыткой как минимум текущие guard пороги, не тюнинговать их:

- symbol активен, scan/Telegram enabled; ready; нет history_pending/candle_pending;
- synchronized() и допустимая stream generation; известная исходная identity не отозвана reset/correction;
- `0 <= G−t0 <= 90000`; отрицательный age не «свежий», а unknown_clock;
- `0 <= G−latest_minute_close <= 90000`;
- `0 <= G−C <= 20000`, bars >= allowed_from; от t0 до C непрерывный проверенный post-trigger prefix;
- P3 delivery_allowed по существующей семантике;
- нет положительного veto по доступным post-trigger наблюдениям.

90с/20с — существующие пороги, **не доказанный безопасный latency budget**. Их повторение в notifier — новое поведение и требует согласования. Минутная свежесть не доказывает полноту 15с. Здоровый feed после reconnect не восстанавливает старый event. Дополнительное консервативное предложение: при изменении detector rules_hash относительно frozen события до HTTP — `REVOKED_SOURCE_INVALID` с reason `rules_changed`; не пересчитывать старое событие новыми правилами. Это новый policy choice, не утверждение о текущем notifier. Переключатель P3 продолжает отдельно действовать по текущей семантике; его изменение не должно воскрешать terminal строку. Не требовать повторного fresh-cross для уже сохранённого события: повторная проверка entry detector не заменяет delivery gate.

`checked_through_closed_at=C`, `checked_at=G`, `tail_interval=[C,G]`, `tail_unknown=true` (если нет отдельного доказательства покрытия), `reference_price=C.close` — обязательная семантика результата OBSERVED_PREFIX. Можно показать current observed price отдельно с timestamp/source, но не называть bid/ask/fill.

В STRICT_COVERAGE требуется покрытие до G; пока оно неизвестно — только hold/expire, не автоматическое разрешение.

## 6. Предлагаемая машина состояний (не смешивать с transport)

Поле `eligibility.status`, отдельно `notification.delivery`:

| Eligibility | Условие / переход |
|---|---|
| `UNCHECKED` | Новое событие; не разрешение отправки |
| `HELD_UNKNOWN` | Временная несвежесть/clock/coverage/неполные данные; без HTTP, повтор только при новом состоянии или после допустимого backoff, до исходного TTL |
| `ELIGIBLE_OBSERVED_PREFIX` | Все OBSERVED_PREFIX условия выполнены на snapshot G; короткоживущий результат **для одной попытки**, не reusable token |
| `ELIGIBLE_COVERED_SNAPSHOT` | Только будущий STRICT_COVERAGE с доказанным покрытием до G |
| `REVOKED_STOP_OBSERVED` / `REVOKED_TARGET_OBSERVED` / `BOTH_TOUCHED_ORDER_UNKNOWN` | Terminal no-send для event identity; повторный возврат цены не отменяет |
| `REVOKED_SOURCE_INVALID` / `REVOKED_INVALID_PAYLOAD` | Reset/correction отозвали источник / неверный payload; не воскресать через repair |
| `EXPIRED` | TTL истёк; terminal, никакого historical catch-up |

Собирать все reason codes; если нужен один primary: source/payload invalid → observed breach → expired → held_unknown → eligible. Отдельный фактический транспортный ACK никогда не стирается этим приоритетом. Off/P3 остаются своими существующими terminal delivery решениями; новые eligibility состояния не должны тайно возвращать их в pending.

При сохранении FIFO HELD_UNKNOWN может удерживать голову очереди до обновления или TTL; не обходить её новым приоритетным scheduler в этой задаче. Это trade-off, который следует измерять offline отдельно. HELD_UNKNOWN не busy-loop: ждать новой версии входов/clock либо существующего pacing; логировать только смену причины/попытку. Если retention/исходный prefix нельзя восстановить без изменения события, hold заканчивается TTL или явным source invalid, но не «забыли gap — стало eligible». Пересмотр ранее терминального veto по исправлению ошибочных рыночных данных — только отдельная ручная процедура/новая запись аудита, не автоматическое воскрешение.

## 7. Место gate и races

1. До дорогого enrichment: быстрые TTL/config/source/known-veto проверки.
2. После **всех await** enrichment: получить единый актуальный snapshot локального рынка и config, повторить весь gate с immutable event S/T/t0. Уже вычисленная informational MTF оценка не фильтр.
3. Атомарно compare-and-set только ожидаемый `pending` этой event identity → `sending`, привязать attempt_id и digest gate snapshot/policy version; параллельный worker не может отправить тот же event.
4. Между финальным gate и HTTP invocation не делать нового await, который скрыто ждёт enrichment/rate-limit. Если транспорт/лимитер обязан ждать, gate повторять после ожидания. Best-effort telemetry не должна влиять на pass/fail и не является источником safety.
5. Любой доступный source invalidator во время HTTP отмечается отдельно. Уже отправленный запрос нельзя «отменить» записью revoked; сохранить ACK/unknown плюс invalidation time/reason. Для увиденного stop/target после invocation до ACK — отдельное `invalidated_during_attempt`, не ложный вывод, что gate видел его до отправки. Не посылать автоматическое корректирующее уведомление в рамках этой задачи.
6. Обозначить `gate_checked_at`, `http_invoked_at`, race interval. Даже шаги без await не гарантируют отсутствие движения на бирже; не заявлять atomic market→Telegram.

## 8. Retry, dedupe и перезапуск

- Сохранить текущую сильную detector dedupe **UNIQUE(symbol,setup_id)**. Prefix accounting identity и delivery identity — разные вещи. Новый trigger той же setup после revoked/expired НЕ становится новой доставкой из-за retry/нового run_id/rules hash.
- Для долговечных ссылок на event добавить opaque стабильный event_uid (не reusable row id); attempt_id новый на каждую HTTP попытку. До реализации миграция/сохранность DB uniqueness — отдельная проверка. Не заменять текущую uniqueness на uid-only.
- 429 после доказанного API rejection: сохранить next_eligible_attempt не раньше retry_after, повторно весь gate; TTL всё ещё от **t0**, не от retry/detection/enrichment. Запрещено сохранять старое ELIGIBLE разрешение. Изменение очередности не требуется: не начинать отдельный retry scheduler без решения.
- 429→hold из-за stop/target/gap/TTL = no-send, не новая identity. Malformed/negative retry_after не должен превращаться в hot loop: безопасная валидация/fallback — acceptance requirement будущей реализации.
- Timeout/обрыв/неизвестный acceptance → unknown, без auto retry. Restart sending→unknown сохраняется; отсутствие ACK не доказательство неотправки. Durable ACK не затирать eligibility/ошибкой финального UPDATE.
- Failed/off/p3_filtered/sent/unknown/revoked/expired не переотправлять автоматически. Ручная команда «повторить unknown» требует отдельного явного согласия на возможный дубль и новой проверки; здесь такой функции не предлагается.
- Legacy event без нужной frozen identity/evidence: `HELD_UNKNOWN`/expire, не достраивать вымышленное прошлое. Restart без доказательного post-trigger prefix не превращает его в свежий сигнал.

## 9. Телеметрия — отдельная ответственность

Существующая `scan_observation` — bounded, process-local, best effort: 4096 identities, 256 actionability attempts; ошибки/eviction не должны выключать или разрешать safety gate. **Нельзя просто превратить null actionability в bool и gate.**

Safety state (включая terminal veto/source invalidation/attempt ownership) должен быть корректен при telemetry OFF, exception, eviction и restart. Новая durable запись gate решения/попытки — предлагаемая часть lifecycle correctness, не расширение raw market logging. Если состояние отправки нельзя надёжно зафиксировать, HTTP не начинать; не путать это с допустимым падением необязательной evidence telemetry. Failures глобальной DB отдельно тестировать.

Обязательные узкие поля: event_uid, attempt_id, policy/mode, checked_at, checked_through_closed_at, market generation/revision, coverage/tail_unknown, stop/target observations с источником и интервалом (не вымышленный exact hit time), reasons, transport outcome. Секреты, URL с credentials и exception values не писать.

Метрики предлагать отдельно: no-send по причинам, held→expired, 429 recheck outcome, unknown acceptance, gate→invocation; detector coverage отдельно от sent latency. Отсутствующие prefixes не исчезают из знаменателя из-за низкого p95 persisted событий. Оптимизацию export/hash/SQLite не смешивать с включением gate; stage1 уже показал synthetic overhead, но не production SLA.

## 10. Минимальный offline acceptance plan для будущего согласованного этапа

Это **план, тесты в этой сессии не запускались**. Табличные cases зеркально LONG/SHORT, sockets/DNS заблокированы, TemporaryDirectory DB, mock Telegram, без server.start.

| Case | Ожидаемо |
|---|---|
| Свежий непрерывный контроль, S/T не тронуты | OBSERVED eligible; tail_unknown явно виден |
| S/T equality и crossing, возврат цены назад | Terminal veto сохраняется |
| S+T одна post-trigger свеча | Both/order_unknown; 0 HTTP; не win/loss |
| S/T в разных барах, reversed arrival, gap перед первым наблюдением | Только допустимый observed order, без fill claim |
| Только trigger-bar high/low пересекал S/T до close | Не post-trigger veto |
| Пост-trigger partial trade hit при отсутствии закрытого бара | Positive veto при валидной временной принадлежности |
| Partial/market obs до t0 или без причинного времени | Не доказательство post-trigger crossing |
| Missing middle bar, truncated retention, duplicate/conflicting bar, NaN/inf | Не eligible; gap не скрывается здоровым suffix |
| t0=C, открытый хвост, нет bars after | OBSERVED честный пустой prefix; STRICT held_unknown |
| TTL 89999/90000/90001ms; future t0 | Boundary pass/pass/expire; negative age hold |
| minute 90с / seconds 20с boundaries; clock stale/скачок | Точные guard границы, неизвестное не pass |
| Stop/target во время enrichment | Финальный gate запрещает HTTP |
| Correction/reset/rules/config/symbol change во время await | Повтор guards; source revoke не воскресает |
| 429, затем stop/target/TTL перед retry | Нет повторного HTTP; TTL от t0 |
| 429 с валидным новым snapshot | Один новый attempt, тот же event/setup identity |
| timeout/transport + restart sending | unknown, 0 auto-retry |
| durable ACK + crash до lifecycle UPDATE | ACK виден, повтор не создаётся |
| два notifier/повторный prefix/тот же setup после revoke | CAS/dedupe не допускают дубль |
| invalidator после invocation | ACK/unknown + during_attempt invalidation, не «отменено до HTTP» |
| telemetry OFF/ошибка/full256/eviction4096 | Точно те же gate/semantic transport decisions |
| DB отказ до claim / после ACK | До claim 0 HTTP; после ACK не утверждать not-sent |
| Manual candidate / legacy no provenance | Candidate без SL/TP gate; legacy unknown не reconstructed |

После реализации отдельно: invariant engine outputs/формул/P3/MTF/queue, targeted + полный текущий suite, canonical overlay/patch equality и независимый review. Не цитировать старые 482 как новый green. Не добавлять новый benchmark/live/shadow/deploy автоматически.

## 11. Что согласовать до кода

1. Режим OBSERVED_PREFIX с явной остаточной неизвестностью либо STRICT_COVERAGE с блокировкой unknown и отдельной data design работой.
2. Касание любого S/T → запрет поздней отправки старого entry; оба уровня в баре → order_unknown; terminal veto без автоматического восстановления.
3. Повтор существующих 90с/20с/clock/source guards в baseline notifier после enrichment; hold_unknown до исходного TTL. Это изменение доставки, не «только telemetry».
4. Сохранение UNIQUE(symbol,setup_id), no retry unknown, no catch-up; отдельный durable eligibility/attempt state, без добавления network requests.
5. Только следующий bounded offline implementation/validation этап после разрешения; никакого рынка/Telegram/торговли/деплоя.
