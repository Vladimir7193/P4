# Trendline LONG v0.1: проверяемый протокол приёмки и сравнения

12.12.2026. **Предлагаемые тесты и gates, НЕ результаты тестирования.** [Гипотеза принята](TRENDLINE-ACCEPTANCE-V01-RU.md), [кодовый план](TRENDLINE-CODE-PLAN-V01-RU.md) ждёт отдельного разрешения. Код/новые fixtures пока не созданы; бэктест не проведён.

## 1. Матрица обязательных проверок

В будущих fixtures хранить OHLC, ms/config, ожидаемые anchors/confirmedAt/armedAt, последовательность event types/reasons/times/IDs. Проверять конкретные значения, не только число pass. Fixtures детерминированы и независимы от часов/сети.

| ID | Проверка | Ожидаемый инвариант |
|---|---|---|
| T01 | ATR warmup/gap; raw pivots, alternating add/replace/swing, geometry/ret/span/quality | ContextAdapter воспроизводит правила текущего Engine до horizontal-specific gates; отдельные fixtures на каждый порог и равенство. Не парсить только итоговые сигналы. |
| T02 | left=4/right=3, все prefixes до/после confirmation; последний незакрытый бар | Опора недоступна раньше close правой третьей свечи; обновление текущего незакрытого OHLC не создаёт setup/signal. |
| T03 | A/B: два внутренних high, более поздний неудачный, B отсутствует/равен A/выше A/на границе p1 либо p2 | Только последняя внутренняя допустимая raw B по принятому определению; нет fallback после неудачи; терминальный `no_anchors`. Равная/выше A не становится нисходящей B. |
| T04 | Равные high слева/справа, simultaneous hi+lo, gap внутри окна | Самый правый по Engine tie rule; dual high/low не B; окно непрерывно; не использовать alternating piv вместо raw high. |
| T05 | Первая пригодная p2, затем замена более низкой/высокой p2, новый p0→p1 | A/B/p2/ATR/SL/target неизменны; `no_anchors/missed/...` не переоткрываются; новая нога — новый ключ. Отказ quality до пригодной p2 учитывается отдельно. |
| T06 | L(t) на A/B и обеих свечах crossover; наивная ошибка «обе against L(now)» | L(A)=A.price, L(B)=B.price; на контрольном падающем участке исправный и ошибочный методы дают разные результаты, ожидается только принятый вариант. |
| T07 | До/на armedAt close выше линии; равенство; shadow-only; следующий close crossover | Проверяются все close от p2 до armedAt включительно; выше → `missed_before_armed`; на armedAt сигнал запрещён; равенство/тень не сигнал; следующий строгий переход допустим. |
| T08 | Armed-bar low<=p2; последующий low=p2/ниже p2 и одновременный trigger | На армировании setup не вооружается; после него `low<=p2` → cancel. Cancel побеждает signal, двойных терминальных событий нет. |
| T09 | Индекс current−p2 =79/80; expiry+trigger; последовательные пробои | На 80 expiry до trigger; не более одного сигнала/терминального исхода на ногу/config/version. |
| T10 | Пропуск TF, duplicate/out-of-order, NaN/неположительные цены, invalid OHLC | Никакой тихой сортировки/дедупликации research-источника; явная ошибка валидации или data event. Непрерывный setup при gap терминален `data_gap`; после разрыва прогреть новый контекст, не достраивать прошлый вход. |
| T11 | Полный replay vs каждый prefix; incremental vs batch; повтор доставки бара/restart | Одинаковые исторические события до доступного close, anchors/config не меняются от будущего. Повтор batch не создаёт новых ID; restart с тем же snapshot восстанавливает состояние и терминальные dedup keys. |
| T12 | Baseline default/off/on + неизменность блоков/исходного файла | Engine/Safety/CCIFilter/EntryCore и baseline events/правила/ключи совпадают с pinned baseline; experimental не попадает в Entry/Telegram. SHORT baseline не затронут. |
| T13 | JSONL roundtrip, sequencing, corrupt/partial tail, write failure, schema/config/version mismatch | Whitelist поля, стабильные hashes/IDs, явная ошибка/неполный run при потере записи. Коррекция новой записью с supersedes, не mutation. UI clear не очищает authoritative ledger/dedup. |
| T14 | Один setup/несколько runs, смена настроек, restart, секретные canary-поля | SetupId устойчив для leg/config/version, runId отделён от него; повтор импорта идемпотентен; новые настройки маркированы. Токены/chatId/proxy credentials отсутствуют в export/manifest/errors. |
| T15 | Signal на k, fill на k+1 open; нет k+1/gap; open<=SL либо >=target | Не fill на signal-close; отсутствующий/разорванный следующий бар → unfilled/missing, не поиск более выгодного fill; outside plan → unfilled/outside_plan; без повторного входа. |
| T16 | Frozen plan, ATR/SL/target invalid; costs fixtures | `SL=p2−0.1*ATR`, `TP=p2+1.618*(p1−p0)` на armedAt; никакого zone/RR/distance gate. Nonfinite/nonpositive/некорректная геометрия → invalid plan. Все стороны costs посчитаны вручную на малом примере. |
| T17 | SL-only, TP-only, оба внутри entry-bar/другого бара, gap через SL/TP | При обоих first touch принят stop-first; stop gap исполняется по min(open,SL), TP gap не лучше TP, далее общий adverse cost model. Ambiguous=true хранится независимо от выбранного консервативного исхода. |
| T18 | Hold timeout 79/80/81, data gap после fill, конец dataset | Exit по close 80-й свечи, entry-bar первая; gap → outcome unknown, не win/zero. Нет полного 80-барного горизонта и нет наблюдаемого выхода → right-censored/missing, не обычный timeout. |
| T19 | H0/T1/H1 на общей мини-истории, no B/несовпадающие сигналы, baseline gates | H0 совпадает с ungated native Engine crossover; T1 строго по гипотезе; H1 только если согласован. Все проходят общий execution. Отсутствие B не удаляет случай из знаменателя H0/H1. Original baseline stream не переименован и не смешан с исследовательскими trades. |
| T20 | Dataset/manifest accounting, повторный CLI, matched subset, метрики/holdout leakage | Повтор воспроизводит decisions/IDs/outcomes; counts сходятся; missing/unknown/unfilled отдельно. Нет пересечения train/holdout связанных горизонтов, нет настройки по holdout, нет «portfolio return» из суммы overlapping events. |

T03 различает правило выбора и проверку пригодности: реализация должна дословно отразить «последний raw pivot-high строго между p1/p2, ниже A» из принятой гипотезы и отдельно объяснять каждый reject. Нельзя задним числом перебирать другие B ради прохождения линии.

Числовой oracle для T06 (единицы t — бары, в fixture переводить в ms): A=(0,120), B=(10,110), значит L(20)=100 и L(21)=99. При armedAt=close бара 20, close[20]=99.8 и close[21]=99.5 есть разрешённый crossover на 21, хотя close падает: 99.8<=100 и 99.5>99. Ошибочная проверка обеих свечей против L(21)=99 его потеряет. Это unit oracle линии/trigger, не готовый OHLC fixture подтверждения pivot; полный fixture должен отдельно обеспечить p2/ATR/непрерывность и отсутствие отмены.

## 2. Какие существующие тесты использовать, а какие не считать green-suite

Источники прочитаны на pinned HEAD; в данном этапе они НЕ запускались.

- `signal-quality-review/flow-integrity-2026-12-12/flow-coverage-regression.cjs` — актуальные D1 fail-closed checks. CLI требует ДВЕ разные версии: исторический HTML с воспроизводимым D1 и текущий candidate; нельзя передать current в оба аргумента, потому что baseline assertion ожидает defect pass. Для будущего запуска сохранить исторический SHA из `SOURCE-INCREMENT-RU.md` и получить exact blob через GitHub, либо выделить candidate-only contract tests отдельным новым тестом, не переписывая историю результатов.
- `signal-quality-review/scripts/audit_core.cjs`, `recheck-2026-12-12/independent-probes.cjs`, `comparison-2026-12-12/html-independent-probes.cjs` содержат assertions, намеренно ожидающие старый D1 false-pass. Их causal/closed/retest/CCI checks полезны как основа, но полный старый suite на исправленном HTML не обязан быть green. Не ослаблять D1 и не менять ожидаемый результат ради зелёного отчёта; создать новый явно датированный contract suite.
- Эти scripts показывают безопасный подход: извлечь и исполнить только проверенные pure blocks в Node `vm`; не запускать весь HTML с сетью/Telegram. Новый loader обязан проверить markers/экспорт, а не молча выполнить не тот диапазон.
- Корневые `test_ui.cjs`/`test_engine.py` относятся к другому UI/Python app. В частности, `test_ui.cjs` ожидает четыре графика и offline server 8877, не standalone scanner. Это дополнительная repo-регрессия при соответствующем diff, не покрытие наклонной. Для нового experimental HTML нужен отдельный UI test с network-deny/mocked data.

Будущие команды после разрешения реализации: `node .../test-context.cjs`, `node .../test-trendline.cjs`, `node .../test-ledger.cjs`, `node .../test-execution.cjs`, `node .../test-compare.cjs`; затем `node .../compare.cjs --manifest <frozen-manifest.json> --out <run-directory>`. Здесь `...` означает `signal-quality-review/trendline-v01`. Это план интерфейса, не доступные сейчас команды.

## 3. Минимальный контракт журнала

**Run manifest:** schema/code commit + SHA-256 exact HTML/modules, detectorVersion, нормализованный whitelist config+hash; venue/category/universe/TF и способ выбора universe с asOf; dataset paths+hash+диапазон+timezone/доступность; costs; ограничения; chronological split/purge policy. Исторический universe «сегодняшний top» помечать survivorship/selection limitation.

**Event envelope:** runId, seq, eventId, setupId/legKey, signalType (`baseline_native`, `horizontal_research`, `trendline_v01`, при одобрении `horizontal_matched`), type, reasonCodes, source bar ID/hash; barOpen/barClose, eventAt, detectedAt/decisionAt либо null+reason в offline. Не смешивать время экстремума, подтверждения, сигнала, фактического получения и fill.

**Setup payload:** p0/p1/p2, A/B extreme time/price/confirmedAt; raw pivot ambiguity flags; armedAt/index, ATR/config snapshot, frozen SL/TP; L(prev/current), оба close и checked inequalities; candidate/reject/cancel/signal states. До setup eligibility журналировать context reject с доступной частичной геометрией, а не придумывать p2.

**Lifecycle:** context_candidate/rejected, setup_armed, setup_rejected (`no_anchors`, `missed_before_armed`, invalid plan/arming и конкретные причины), setup_cancelled (`data_gap`, expiry, p2 violation), signal, fill/unfilled, outcome/unknown/censored, data_error, correction. Terminal state имеет одну первичную причину согласно приоритету; дополнительные failing checks можно хранить отдельно. Журнал не является dedup-store; оба состояния нужны для restart/replay.

Каждая допустимая нога видна даже без сигнала. Denominators: eligible legs → armed/rejected → signalled/cancelled/still-active → filled/unfilled → resolved/unknown/censored/open. Cohorts сводятся отдельно, не складывать несопоставимые числа. Event-time replay не воспроизводит реальную доставку/latency, если receive-time данных нет.

## 4. Общий execution и честное сравнение

Действуют формулы/приоритеты раздела 5 [принятой гипотезы](TRENDLINE-HYPOTHESIS-V01-RU.md). Предлагаемое уточнение cost-конфигурации: явно задать spread и adverse slippage на entry/exit, fee rates и basis, единицы измерения; либо заменить это recorded bid/ask model с известной доступностью. Не вычитать spread второй раз, если fill уже основан на стороне bid/ask. Fee отдельно от fill, funding при применимости — учесть либо явно указать исключение и не выдавать результат за полный net. Без конкретного cost manifest численный net результат не публиковать; zero-cost — только gross sensitivity, не «бесплатная реальность».

Для LONG после next-open adverse costs проверить fill>SL и fill<TP. Risk unit R = fill−SL (до fees), если положителен; сохранять также frozen reference risk, execution costs и net PnL, чтобы было видно влияние gap/fill. У обеих политик одинаковая функция execution, но собственные время сигнала и уровни собственного setup; не переносить поздний T1/H0 signal на раннюю цену другой политики.

Ограничения сравнения обязательны в отчёте:

- H0 и T1 отличаются не только наклоном, но и first-p2/arming/cancel lifecycle; optional H1 уменьшает этот confound, но это уже стандартизованный research comparator, не production baseline. Ни один matched-only срез не заменяет полный coverage.
- OHLC не раскрывает путь внутри бара. Stop-first — консервативная конвенция, НЕ реконструкция фактического порядка. Публиковать число/dолю ambiguous; дополнительно можно давать bounds stop-first/target-first при неизменном протоколе. Меньший TF уменьшает, но не гарантирует устранение ambiguity; receive/order-book данных нет.
- MAE/MFE с полного exit-bar могут включать движение ПОСЛЕ фактического выхода. Отдельно указать bar-based proxy/bounds либо исключить неразрешимую часть; не выдавать их за точный внутрисделочный excursion. Entry-bar next-open известен, последовательность дальнейших экстремумов неизвестна.
- REST candles/1000-bar snapshots не доказывают прежнюю causal availability и могут содержать revisions. Offline causal по времени закрытия — условная модель; live latency/реальный fill не доказаны.
- Overlapping signals/TF/символы зависимы. Не суммировать R в портфельную доходность, не заявлять portfolio drawdown без отдельного capital/exposure/concurrency protocol. Out-of-sample confidence/intervals учитывать зависимость, например блоками по времени/инструментам; при малом числе блоков вывод ограничить.
- Заранее фиксировать universe/TF/период, contiguous warmup, split/purge с учётом setup/holding horizon, издержки и параметры. Holdout не использовать для выбора B/rules/filters. Изменения после просмотра требуют нового unseen периода.

Минимальный отчёт: counts/coverage/reject reasons и missing по всем arms; paired legs и unmatched отдельно; event latency/arming delay (без выдуманной live latency), fill/outside-plan, resolved/unknown/censored, bar ambiguity, gross/net expectancy в R, распределение и uncertainty, MAE/MFE с оговоркой. PnL в валюте — только при явном size/notional. Win rate сам по себе не критерий качества.

## 5. Итоговая приёмка

Технический GO: все T01–T20 в согласованном scope проходят на exact artifact hashes; независимая ручная сверка маленьких fixtures; исходный scanner неизменен; events/reasons восстанавливаются из данных+manifest; секретов/сети/отправки нет. При несовпадении теста или потерях ledger — STOP, не выпускать статистику качества.

Исследовательский GO: frozen dataset/config/costs, не скрытые missing/coverage, отдельный untouched holdout и честный отчёт ограничений. Нулевая/отрицательная/неопределённая разница допустима. Технический pass не означает прибыльность, соответствие авторскому методу или готовность к реальной торговле. Paper-run/live/ордера требуют следующего отдельного решения.
