# Аудит «правила автора → scanner → evidence → acceptance»

Дата: 11.12.2026. **Аудит, не изменение стратегии, не выпуск, не подтверждение прибыльности.**

## 1. Исходная точка и фактически выполненное

Репозиторий `Vladimir7193/P4`, целевая ветка `tasklet/event-semantics-latency-2026-12-11`. Код/прежние документы прочитаны на commit `a4238df38bbf08260af0a736072a7fca2c01d724`. Стартовый documentation-only checkpoint опубликован отдельным commit `3806c8cb9a90fb1262d5f6147072b70eef1ee1f1`. Код в этом аудите не менялся.

Проверен пользовательский ZIP `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`: SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Использована внутренняя папка `Bybit-Scanner-MANUAL-MTF` и overlay `projects/bybit-scanner/implementation/`, не исторический код корня. Отдельно прочитаны фактические engine, server producer/freeze/enrichment, manual_timeframes, event_contract, P3 и MTF из ZIP, релевантные тесты и прежние source/review документы.

Получены доступные web-извлечения первичных видео указанного канала. Указатель, короткие выдержки, происхождение и ограничения: [AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md](AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md). Авторство видео согласуется с handle, но **текст транскрипта получен через web-посредник, не удостоверен автором и не проверен по аудио/кадрам**. В новых извлечениях нет сегментных таймкодов. Слово «автор» ниже означает речь, представленную этим ограниченным текстом, не независимую аттестацию каждой фразы.

Новый ограниченный offline-прогон: **35 tests OK**, Python 3.15.1, pure modules engine/P3/MTF. Runner запрещает socket connect/connect_ex/create_connection/getaddrinfo, server не стартует. Лог/runner/SHA: `results/rules-audit-2026-12-11/`. Это **не** новый полный 457-прогон, не повтор invariance и не реальный рынок. Прежние 457 OK и differential PASS остаются результатами FINAL-VALIDATION, не выдаются за выполненные здесь.

## 2. Главный вывод

Есть источниковая опора для общей идеи: волновой контекст, локальная структура, дивергенция, наклонная и сценарий отмены. Но нет достаточной опоры для утверждения, что **конкретный набор обязательных фильтров scanner** — точная методика Игоря Андреева. Геометрия шести pivots, CCI settings, ATR-зона/буфер, strict closed cross, target и R/R — воспроизводимые кодовые допущения, а не доказанные универсальные авторские правила.

Поэтому честное следующее улучшение — качество разметки/объяснения и проверяемость гипотез, не немедленное добавление фильтров. Из этого аудита не следует, что текущие сигналы хорошие/плохие в торговом смысле, и не следует ожидаемое улучшение precision/доходности после рекомендаций.

## 3. Матрица трассируемости

Номера строк относятся к input commit выше. `I/` = `projects/bybit-scanner/implementation/`; `Z/` = внутренняя папка проверенного исходного ZIP. A1–A3 — источники в digest. Названия тестов — контракт кода, а не подтверждение автора.

| Область | Источник / поддержанный смысл | Фактическая реализация | Evidence / неизвестное | Acceptance / статус |
|---|---|---|---|---|
| Кандидат и вход | A1/A2 обсуждают контекст и разрешение на вход, не любой сетап как сделку | `I/server.py:943–976`, `985–1007`: manual candidate отдельно от baseline event; native timeframe candidate не вызывает entry | event_type, trigger_evidence, hashes; author/fill unknown | Сохранять разделение, тесты manual candidates/timeframes и event contract уже существуют; не маркировать candidate как author entry |
| Пять волн | A1/A2: пять волн контекстно; A3: степень/время важны | `I/engine.py:102–135`: строгие pivots, 6 чередующихся экстремумов, геометрия простого импульса, без полной вложенной грамматики/диагоналей; `173–247` setup | points и confirmed_at есть; degree=null. Наличие wave_grammar в ZIP не делает его gate этого engine | `test_five_wave_both_directions_valid_and_invalid` OK; нужны внешне размеченные same-degree positive/negative, чтобы оценить соответствие, а не только счёт pivots |
| Чувствительность/степень | A1: настройки зависят от масштаба; A3: большая коррекция соразмерна по времени | `I/engine.py:12–30`, `173+`; `I/manual_timeframes.py:106–112`: одни rules используются на 7м/15м/1ч/2ч/4ч, возраст в барах | timeframe ≠ доказанная Elliott degree. Общие параметры — инженерное решение | Не вводить новые sensitivity/ratio пороги из речи; сначала аннотировать степень и сравнить disagreement без изменения gates |
| Дивергенция | A2 подтверждает роль дивергенции на 7м; описание упоминает RSI, параметры неизвестны | `I/engine.py:76–90,162–170,208–227`: CCI(20) hlc3 по умолчанию; wave3/5 и опционально совпадающие oscillator pivots | CCI values/точки сохранены, авторский индикатор/параметры не установлены | Раздельные positive/negative в двух modes существуют; нельзя назвать CCI(20) авторским обязательным фильтром |
| Историческая зона | A1 качественно учитывает ликвидность; авторский баланс в прежних review unresolved | `I/engine.py:138–159,232–235`: old pivot wick/body zone с ATR tolerance, обязательна | Это не order book и не доказанный авторский баланс/FVG. OHLC не доказывает отсутствие сделок или заявки | Не заменять balance формулой wick zone/FVG. Нужен source-backed numerical exemplar; сейчас unknown |
| Локальная наклонная | A1/A2: пробой наклонной в контексте; точная «последняя коррекция» не установлена | `I/engine.py:269–291`: подтверждённые локальные pivots после экстремума setup; последние 2 H для LONG / L для SHORT; по умолчанию локальные 6 pivots; directional slope; fresh strict cross по close двух 15с свечей | frozen anchors, availability, line projection at bar-open и оба close (`313–325`) есть; привязка к авторской degree/last correction неизвестна | `test_strict_close_cross_not_wick_or_equal_or_already_crossed` OK. Это тест кодового close-cross, не доказательство, что автор отвергает wick/touch |
| Время подтверждения | Авторские примеры требуют контекста; точные online availability не заданы | `I/engine.py:105–113,245–247,266–269`: right-wing confirmation, закрытые данные, post-setup decision | confirmed_at pivot — open time right-wing bar, доступность позже на duration; это явно записано в evidence | `test_pivot_needs_closed_right_wing_and_records_confirmation` и preconfirmation guards OK. Для внешнего примера нужно поле available_at, не только extremum_at |
| Entry / SL / TP / RR | A1: stop под указанным минимумом/отмена, пример равенства 1→5; A2/A3: адаптивное управление | `I/engine.py:292–312`: entry=last completed 15с close, SL=край setup/30 local bars ±0.15 setup ATR, TP=point4, RR≥1.5; distance≤1 ATR и zone gate | Прозрачная формула, но не авторски подтверждённый универсальный алгоритм. Close не executable price/fill | `test_zone_no_chase_rr_and_local_five_guards` OK. Нельзя «исправить» target/RR на иной коэффициент по одному примеру автора |
| P3 | В новых источниках не установлены определение/формула P3 | `Z/p3_assessment.py:12–18,59–73`: старшая линия точек 2–4, состояние за ней, не обязательно fresh cross; SHORT экспериментальное зеркало | author_rule_verified=false. Это не локальная линия I/engine; confirmed — статус оценки, не авторское подтверждение | `test_three_states_and_both_directions`, touch/future guards OK. Нужны тест/описание двух разных линий и двух разных смыслов cross |
| Strict P3 и selection | Авторская обязательность не установлена | `Z/p3_assessment.py:78–79`; `I/server.py:971–978,1391–1406`: baseline event сохраняется всегда, strict регулирует Telegram eligibility при detection и перед send | Поэтому «все оценки только информационные» без оговорки strict — неточно; baseline не фильтруется, отправка может | Проверять отдельно полный baseline universe и notified subset; не вычислять quality по одним sent. Никакого изменения strict в этом аудите |
| MTF liquidity | A3 подтверждает роли нескольких TF, A1 — качественную ликвидность, не формулу scanner | `Z/mtf_liquidity.py:1–38,108–182`: native 1ч/4ч, pivots10/10, Wilder ATR14×.3×1.5, extra closed bar, max5 pools/side, closed invalidation; `I/server.py:1227–1277`: info enrichment | Это приближение приложенного индикатора, не авторский order-flow/баланс, не filter. Есть исторические fetch до 600 и timeout8s — они существовали до overlay; новых запросов аудит не добавлял | MTF confirmation/extra bar/future exclusion/width/sides tests OK. Не превращать hit в «надёжнее» без заранее размеченной независимой выборки |
| Исполнение/уведомление | Речь об entry не даёт фактический fill scanner | `I/event_contract.py:freeze/project`: API acceptance отдельно от delivery/read/execution, price_semantics unknown | bid/ask/depth, causal market time и executable price остаются unknown | Прежний 457 contract coverage не повторялся; тесты API acceptance не оценивают сделки/доходность |

## 4. Конкретные gaps, подтверждённые чтением кода

### G1. Разные reference для 7м candidate

`I/server.py:998–1000`: MTF reference price для 7м candidate берётся из **последней 1м свечи**, для native TF — из его последней свечи. `I/server.py:222–223`: observation bar_close_at для 7м candidate берётся из **последней агрегированной 7м свечи**. В ZIP `00-MTF-LIQUIDITY-ALERTS-RU.md` сказано о close последней свечи таймфрейма кандидата: для 7м это слишком широкое/неточное описание.

Это уже отмечено старым checkpoint как last1m, но фактическая неоднозначность документации остаётся. Не следует молча менять reference на 7м: это может изменить MTF labels. Сейчас точно различать `setup_bar_close_at` и `mtf_reference_price/bar_time/timeframe`. Кандидат может быть обнаружен позже своего setup close; это не само по себе causal latency.

Предлагаемый будущий observational acceptance: fixture с разными последними 1м и агрегированным 7м close должна явно показать выбранную цену, TF и время reference в API/export/UI, не меняя прежний MTF hit/status или event eligibility. Изменение самой цены reference — отдельное решение/сравнение, не косметика.

### G2. Неполная воспроизводимость MTF по evidence export

`I/server.py:210–216`: frozen input prefix включает setup_bars (для 7м это minutes) и bars15. Позднее `1239–1269` enrichment использует native 1ч/4ч histories и mixed recent closed 1м/15с, обрезанные по as_of. Эти полные фактические MTF-входы отдельно в prefix не замораживаются. MTF result/version/code_hash/evaluated_at сохраняются (`1274–1277`), но **сохранённый результат не равен replayable raw input snapshot**.

Это ограничение охвата доказательств, не доказанная ошибка самого MTF расчёта. Возможное последующее улучшение: snapshot/hash именно использованных closed histories+recent events+reference+as_of/grace+source TF, отдельный assessment input ID. Приоритет — сначала schema/test plan; SQLite/hash overhead не измерен, новые сетевые запросы запрещены. Acceptance: offline replay из сохранённого MTF snapshot даёт тот же status/pools/matches; добавление future/open bars ничего не меняет; unavailable не превращается в outside; baseline/queue поведение invariant.

### G3. Статусы и численные тесты не валидируют author fidelity

Авторские источники показывают выбор контекста, степени и изменение гипотез. 35 текущих тестов доказывают соответствие реализации её fixtures, а прежний invariance — сохранность baseline после observation overlay. Ни то ни другое не устанавливает истинность разметки, precision/recall, прибыльность, live latency или исполнение. P3 confirmed и liquidity hit должны читаться в этом смысле.

## 5. Приоритеты без обещания quality lift

**P0 — сейчас, выполнено документами:** трассируемость источников, границы транскриптов, матрица допущений, G1/G2, точный scope тестов и продолжение.

**P1 — следующий небольшой этап без изменения gates:** согласовать observational schema/test-only план G1 (раздельные reference price/time) и G2 (replayable MTF evidence); либо выбрать только G1 как самый узкий. Не менять численные reference, formula или сетевой профиль. До реализации оценить размер snapshot/SQLite overhead и миграцию; сохранять инвариантность event fields, eligibility, queue/TTL/retry. Отдельное разрешение перед code changes.

**P2 — source validation, прежде чем улучшать signal rules:** взять два заранее выбранных участка сохранённых материалов DnVzKVdBuY0 (пример наклонной 20:33–21:31 и отрицательный 21:39–22:35) и сверить аудио/непрерывный график, опоры, degree, availability, trigger, отмену. Старые review прямо говорят, что точный numerical exemplar ещё не готов. Если сохранённых материалов недостаточно, зафиксировать unknown и согласовать способ доступа, не дорисовывать правило. Источник с противоположным исходом нужен для проверки смысла, не для оценки win rate.

**P3 — только после отдельного согласования изменения сигнальных правил:** зарегистрировать точную гипотезу (например degree/line choice), заранее зафиксировать разметку и критерии; сравнить baseline/hypothesis на отдельной, хронологически отложенной выборке без подглядывания и без tuning по текущим 100 candidates. Метрики source agreement и operational false positives отделять от торгового результата; не считать sent-only denominator. Любые assertions о precision/recall возможны лишь при достоверных labels; модель исполнения/комиссий и PnL — отдельная работа с новым scope.

## 6. Продолжение и воспроизведение

1. Читать PROJECT-CONTEXT, верх CHECKPOINT, FINAL-VALIDATION, этот аудит и source digest. Прежние факты не переписаны.
2. Проверить ZIP SHA, создать новую изолированную копию ZIP+overlay (`prepare_worktree.py`), не установленную data/settings.
3. Для узкой проверки: `python results/rules-audit-2026-12-11/run_pure_audit_tests.py /absolute/isolated/Bybit-Scanner-MANUAL-MTF`. Проверить hashes по manifest. Полный 457 suite / invariance использовать только когда задача требует; 35 tests их не заменяют.
4. Следующее решение пользователя: observational G1-only либо G1+G2 design; source-validation P2 можно отдельно согласовать. Не начинать изменение trading filters/formulas, MTF reference, strict switch или live shadow на основании самого аудита.

Не выполнялись server startup, Windows/BAT/browser, live Bybit/Telegram/proxy, 100-pair load, deployment/main/PR/merge. Секреты не использовались. Бюджет пользователя 400 credits учитывается промежуточными checkpoint, не обещанием точного enforced cap. SQLite tables/triggers требуют backup и осознанного rollback; простой removal overlay не является проверенным откатом.
