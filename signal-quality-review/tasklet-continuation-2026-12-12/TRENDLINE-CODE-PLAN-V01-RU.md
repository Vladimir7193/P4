# Trendline LONG v0.1: конкретный план изменений, НЕ реализация

12.12.2026. [Гипотеза уже принята](TRENDLINE-ACCEPTANCE-V01-RU.md). **Ни один описанный ниже кодовый файл пока не создан/изменён. Требуется отдельное разрешение реализации.** План не обещает улучшения торговых результатов.

## 1. Точки привязки к текущему коду

Все ссылки закреплены на проверенном HEAD `9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695`, а не на плавающей ветке.

| Факт текущей реализации | Следствие для изменения |
|---|---|
| [Engine.atr/closed/quality/tradePlan/analyze, 74–154](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L74-L154) | Сохранить исходный Engine без правок; `closed` удаляет дубли/невалидные строки и сортирует — не использовать это как единственный валидатор research-истории, иначе скрываются проблемы источника. |
| `analyze.add`, `piv`, `changed`, поиск hi/lo локальны; [99–133](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L99-L133) | Возвращаемого `active` недостаточно: внутренние сырые high B потеряны, ранние версии p2 и причины отказов не экспонированы. Нужен отдельный causal ContextAdapter. |
| В `analyze` p1+buffer и pre-arming p1/p0 validity предшествуют active; signal проходит tradePlan, [120–149](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L120-L149) | Нельзя заменить одно поле `level` наклонной: это изменило бы доступность кандидатов, время и отмену. Нельзя считать `signals` полным ledger кандидатов. |
| [cycle/attach, 340–380](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L340-L380) | Live получает максимум 1000 свечей, имеет watermarks/ограниченный catch-up и записывает только видимые новые сигналы. Нельзя использовать эту политику отбора как offline dataset. |
| [saveNow/history/seen, 278–307](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L278-L307), [CSV 484](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L484) | Mutable bounded cache, не authoritative append-only журнал; новые ключи/схема отдельно от baseline seen/history. |
| [EntryCore.create/step 494–507](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L494-L507) хранит горизонтальный `s.p1.p`; [Entry.enroll/observe 580–599](https://github.com/Vladimir7193/P4/blob/9c72a5432bf7bdaf5a2bf4fd7f586b84c67df695/bybit-012-scanner-v1.3.0.html#L580-L599) | Не подключать trendline к retest/flow/рассылке и не применять Safety с горизонтальной семантикой. D1 coverage остаётся нетронутым. |

`engine.py`/`index.html` — другое приложение. Их тесты не доказывают корректность standalone HTML. `signal-quality-review/wip/research_core.js` содержит bounded наблюдения за breakout (40 samples, 60 followup bars), не полный журнал всех ног и не 80-барный outcome protocol; не повышать WIP в статус готового решения.

## 2. Предлагаемая структура без подмены текущего режима

Сначала offline модули в новом каталоге `signal-quality-review/trendline-v01/`:

| Будущий файл | Контракт/ответственность |
|---|---|
| `context-adapter.js` | `validateBars`, `collectContextEvents`: closed-only, ATR gap-reset, raw hi/lo confirmation, alternating chain, geometry/quality; хранит extreme-time и confirmation-time. |
| `trendline-core.js` | `lineAt`, `createSetup`, `stepSetup`, `replay`: чистый LONG state machine без DOM/сети/часов/хранилища; замороженные anchors/config/план. |
| `event-ledger.js` | Whitelist schema, stable IDs/configHash, ordered immutable events; проверка версии и replay. Не копировать localStorage/settings целиком. |
| `research-execution.js` | Общие frozen plan, next-open fill, costs, exits/unknown и метрики; не Engine.tradePlan. |
| `compare.cjs` | CLI по локальным OHLC+manifest: T1 и H0, baseline native observations отдельно, JSONL ledger + summary/CSV; никаких live API. |
| `test-context.cjs`, `test-trendline.cjs`, `test-ledger.cjs`, `test-execution.cjs`, `test-compare.cjs`, `fixtures/*.json` | Малые вручную проверяемые fixtures, prefix replay, регрессии и ожидаемые причины/времена. |

Вторая поставка после успешного offline gate: отдельный `bybit-012-scanner-trendline-v0.1.experimental.html` с явной надписью experimental LONG, исходный `bybit-012-scanner-v1.3.0.html` побайтно неизменен. Это отдельный исследовательский режим/артефакт, не переключение default у существующего пользователя. Предлагаемый `build-experimental.cjs` воспроизводимо встраивает проверенные pure modules в один HTML (чтобы не было двух ручных реализаций); `test-experimental-ui.cjs` проверяет disabled-by-default и отсутствие маршрута в Telegram/Entry. Исходные блоки baseline в копии неизменны; UI и состояние нового режима изолированы. Никакой загрузки кода с CDN.

## 3. Уточнения инженерного интерфейса, предлагаемые к одобрению вместе с планом

Это не новые торговые фильтры, а раскрытие неявных границ принятой гипотезы. Если пользователь не согласен — изменить план ДО кода, не молча менять гипотезу.

1. **«Первая пригодная p2»**: первое причинно подтверждённое LONG low→high→higher-low, прошедшее существующие `add`/swing, len/ret/span и включённый quality gate (ATR для quality — на p1, как сейчас). ContextAdapter повторяет эти правила и pre-arming p0-validity из `analyze`. Горизонтальные p1-close validity/trigger, RR/zone/distance и будущий успех линии в определение пригодности НЕ входят. После этого нога потребляется даже при `no_anchors/missed/invalid`; последующая более выгодная p2 не спасает её. Quality/geometry rejects до пригодной версии журналировать, но не выдавать за `no_anchors`.
2. **Confirmation clock**: `pivot.confirmedAt = bars[j+right].t+ms`, `armedAt = p2.confirmedAt`; старое Engine `confirmed` — open-time подтверждающей свечи, не использовать его напрямую как close-time. ATR plan фиксируется на этой свече. `detectedAt` — отдельное наблюдение, в offline не выдумывать live latency.
3. **Неоднозначные high/low**: raw high помечается одновременно с raw low, но B с обеими метками запрещена. При равных high выигрывает правый согласно текущему окну Engine; непрерывность проверяется целиком. A/B должны быть подтверждены не позже armedAt; выбор B по extreme-time, не «самой красивой» цене.
4. **Первичная база H0**: точный `Engine.analyze` с общей frozen context-конфигурацией, `riskEnabled=false`, `maxEntryATR=0`; `buffer=0` зафиксирован заранее для сравнения p1-close. Сохраняются его native context lifecycle, время crossover и отмены. План H0 пересчитывается по общему протоколу из p0/p1/p2 и ATR на `confirmed`; исходный Engine plan не используется для исходов. Отдельный original-baseline stream при исходных настройках сохраняется без переименования в H0.
5. У H0 возможны signal на подтверждающей свече и уточнение p2, а у T1 — first-p2/freeze/более строгая отмена. Поэтому первичное сравнение оценивает **две целые политики**, НЕ изолированный эффект наклона. Дополнительный H1 на общем first-p2 ledger с теми же доступностью/expiry/p2-cancel/next-bar правилами и horizontal p1 crossover предлагается как заранее обозначенная ablation, не замена native H0. Не требовать наличия B для H1. Выводы по matched subset только дополнение к полному coverage.
6. **Хранилище**: первая версия — authoritative JSONL, записываемый offline CLI с явными ошибками записи и manifest/hash; UI cache/ручной export не обещают долговечность. Для live append-only persistence понадобится отдельно выбрать хранилище/объём/restart policy. В текущую поставку live-сбор полного журнала не включать.

## 4. Этапы и stop/go gates

**G0 — сейчас:** опубликовать только принятие/план/протокол, показать пользователю и ждать явного OK на реализацию с границами поставки. Одобрение документационного коммита не снимает G0.

**G1 — причинное ядро и контекст:** реализовать adapter + pure state machine + fixtures. До UI/comparison пройти T01–T12 из протокола; подтвердить parity context-правил и invariance baseline. Любое неожиданное расхождение — blocker, не «новый фильтр».

**G2 — журнал/общий execution/comparator:** реализовать JSONL, manifest, H0/T1 (H1 если одобрен), costs/fill/exit и accounting всех rejects/missing. Пройти T13–T20, один и тот же replay даёт те же event IDs/решения; провести ручную проверку мини-набора. Сначала синтетика, не заявление о качестве.

**G3 — воспроизводимый offline отчёт:** до чтения holdout зафиксировать universe/период/TF/доступность/costs/config/hash и границы выборок. Проверить dataset, затем один frozen holdout run; отчёт coverage, latency, исходов и неопределённости. Недостаточно данных — результат «неопределённо», не оптимизация порогов.

**G4 — отдельный experimental HTML:** только после G1/G2; явное opt-in, независимые namespace/keys, новые график/таблица/экспорт, проверки baseline-off/on и запрета отправки новых событий. Нельзя использовать `freshAfter` live-фильтр как offline ground truth. Автоторговля, SHORT, trendline-retest, CCI/flow gates, оптимизация, production default и live durable collection остаются вне плана; для них новое согласование.

Порядок поставок можно сократить до G1–G3 по решению пользователя; UI не является условием проверки гипотезы. В каждом кодовом коммите — точный diff, тестовые команды, артефакты и checkpoint. На любом провале gate остановиться и сообщить, не расширять scope.

## 5. Источники и статус проверок

Прочитаны текущий HTML, принятая гипотеза/REPORT/ADDENDUM, [предыдущий validation contract](../current-head-recheck-2026-12-12-0839/VALIDATION-CONTRACT-RU.md), pure offline tests и WIP core. В этом документальном этапе тесты НЕ запускались, код НЕ исполнялся/изменялся, рыночные данные НЕ запрашивались. Результат — план, не тестовый сертификат. Полная матрица будущих проверок: [TRENDLINE-TEST-PROTOCOL-V01-RU.md](TRENDLINE-TEST-PROTOCOL-V01-RU.md).
