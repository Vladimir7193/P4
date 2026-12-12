# Как улучшать качество сигналов: приоритеты и новый проверяемый witness

12.12.2026. Проверенный HEAD `c82b673f916bab066e2db37a25158f2e3cf03346`, ветка `tasklet/event-semantics-latency-2026-12-11`. Это **отчёт/исследовательские проверки**, не новая версия scanner, не разрешение live-запуска. Main, runtime, настройки и архивы не изменялись. Никаких exchange/Telegram/proxy requests или trading.

## Короткий ответ

**Сначала не допускать выдачи уже экономически ушедшего входа как actionable opportunity и убрать необязательные задержки доставки. Затем отдельно проверить усиление структурного подтверждения P3 и контекст ближайшей встречной ликвидности. Ретест — отдельная, пока не подтверждённая авторским первоисточником гипотеза, не обязательная «поправка стратегии».**

Из этого сейчас доказан только инженерный пробел: существующий delivery gate не гарантирует сохранение minRR при новой цене/издержках. Предиктивная полезность любых изменений, precision/recall и доходность **не установлены**. Уменьшить число уведомлений не значит улучшить качество. Не предлагается просто повысить minRR, заменить CCI на RSI или одновременно включить несколько фильтров.

## 1. Что действительно проверено в репозитории

- HEAD ветки совпал с предоставленным checkpoint. Main: `b68017914d9ab689445f4c9de274b617609003f4`.
- [Точный последний диапазон](https://github.com/Vladimir7193/P4/compare/7682f7b21f45b5528e104a85891d98e9ef0aa94d...c82b673f916bab066e2db37a25158f2e3cf03346): один commit, ровно10 добавленных report/check files, без runtime. **Вся ветка** на63 commits впереди main; общий compare вернул лимит300files и possiblyTruncated=true. Поэтому «в ветке только10 изменений» — неверно; полный branch-vs-main diff этим не сертифицирован.
- Original ZIP SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`; candidate ZIP SHA256 `aba4bf9d8f3498e10ca18ffa27ab7062b2e17419eda8cf0ef347b5631a04fe4c`. Все67 hashes из FINAL-MANIFEST совпали. Evidence: `evidence/artifact-verification.json`.
- Прочитаны предыдущие `quality-audit-2026-12-12/{HANDOFF,REPORT,NEXT-EXPERIMENT}-RU.md`, актуальный `session-2026-12-12-resume/{CHECKPOINT-RU.md,FINAL-MANIFEST.json}` и `independent-audit-2026-12-12/SOURCE-EVIDENCE-REVIEW-RU.md`. Не повторялся большой535-test audit/1490-entry invariance: его ограничения остаются в силе.
- Новые focused regression: **28/28** (`test_engine`, `test_engine_release`, `test_p3_assessment`); новые formula/control tests **5/5**. Stdlib, Python3.15.1, без установки dependencies. Полный suite, notifier integration, actual WS, Windows/endurance не запускались.

## 2. Пять приоритетов — already / proposed / механизм / критерий

### P0-A. Проверять экономическую пригодность в момент доставки, не только возраст сигнала

**Уже есть:** в `engine.py:291–306` anti-chase `max_entry_atr=1`, historic-zone gate, SL с ATR-buffer, target волны4, **gross** minRR1.5. Они используют прошлый закрытый15s close. В `stale_delivery.py` есть TTL90s, отказ при известных SL/TP touches, unknown/gap guards. Уведомление уже честно пишет «Entry — прошлый close, не исполнимая цена» и «R/R до комиссий». Это не ошибка UI и не отсутствие любых freshness-проверок.

**Предложение, не реализовано:** отдельный opportunity assessment непосредственно перед отправкой: fresh bid/ask доступные к этому моменту (long — ask, short — bid), quote age/clock, spread, tick/lot metadata, текущий distance-to-zone и **net** reward/risk с зафиксированными fees/slippage assumptions. Замороженный detector trigger/entry/SL/TP не переписывать. Missing/stale quote → explicit unknown, не invented executable price. До проверки пользы — shadow annotation, не скрытое изменение baseline. После одобрения можно отдельно тестировать suppress/label «вход уже ушёл».

**Почему это может помочь:** цена не обязана дойти до SL/TP, чтобы RR упал ниже исходного minRR; небольшой абсолютный cost особенно важен при узком stop. TTL не является ценовым ограничителем. Новый эксперимент ниже подтверждает этот контрактный пробел, не его частоту на рынке.

**Recorded A/B:** одинаковые immutable signals; A — текущий delivery, B — одна price/cost policy с заранее заданными порогами. Считать matched opportunity netRR-at-invocation, долю outside-zone/insufficient-room, unknown quotes, полезные подавленные opportunities и задержку. Если после валидации policy утверждена, deterministic gate должен давать0 разрешённых actionable rows с известным netRR ниже объявленного порога; unknown отдельно. Это проверка соответствия policy, не доказательство alpha. Precision/recall/netR — только с independent labels/fills и untouched holdout. Не ужесточать исторический gross minRR1.5 без отдельного теста.

### P0-B. Не заставлять сигнал ждать информационного enrichment; уменьшать price-age, не ослабляя guards

**Уже есть:** bounded latest-pending admission, immutable tickets, rejection stale/unknown, финальная delivery recheck после enrichment; нет unbounded catch-up. В notifier перед отправкой ожидается `enrich_notification_liquidity`; `_enrich_notification_liquidity` может делать два REST запроса в `asyncio.timeout(8)` и последующий `to_thread(analyze_liquidity)`.

**Предложение:** сначала профилировать отдельные detection→queue→enrichment→invocation endpoints; затем независимо проверить warm/bounded cache и вынос необязательной MTF-информации из критического пути. Не делать fire-and-forget Telegram без audit/dedup. Если контекст недоступен к deadline — explicit unavailable; доступность позже не подмешивать в historical decision. Timeout8s ограничивает fetch block, **не доказанный upper bound всего enrichment**, analysis и scheduling отдельно. Ничего не обещает «станет на8s быстрее».

**Механизм:** даже неизменный правильный detector может доставить менее пригодную возможность после ожидания необязательной справки; последовательный notifier может задержать последующие события. Фактическая частота/масштаб ещё не измерены. Убирать final safety check или продлевать TTL ради delivery-rate нельзя.

**Recorded A/B:** одинаковые tickets, signals и guards; меняется только enrichment scheduling. Сравнить p50/p95/p99 с N и censored, time-in-stage, netRR/price drift к invocation, unknown/expired/dropped counts. Acceptance: semantic signal hash unchanged;0 safety/dedup violations; заранее зарегистрированный latency budget соблюдён на полном workload и useful opportunity coverage не ухудшилась сверх объявленной границы. Synthetic elapsed schedule не публиковать как live latency.

### P1-A. Сравнить существующий strict P3 с information-only, а не добавлять второй неясный индикатор

**Уже есть:** local five по default обязательна; fresh closed-cross локальной линии обязателен. Старшая линия **не отсутствует**: `assess_p3` аннотирует состояние за экспериментальной линией волн2–4. `p3_strict=False` по default; delivery может отфильтровать not_confirmed/insufficient_data при включённом strict. Сам `entry_15s` от strict не меняется.

**Предложение:** отдельная preregistered ablation **existing** information-only vs strict, без одновременной смены pivot/TF/CCI/minRR. Сначала проверить source-to-code определение опор и доступности, затем blinded labels и untouched chronological holdout. Не называть P3 «подтверждённой сделкой Андреева»: здесь это state-beyond, не обязательно второй fresh-cross.

**Механизм/риск:** подтверждение старшей структуры может исключить локальные контртрендовые пробои; но запоздание или слишком грубая линия могут отсеять ранние хорошие входы. Это гипотеза, не найденное улучшение. Insufficient_data не смешивать с not_confirmed.

**A/B критерий:** paired precision uplift с uncertainty должен превысить заранее заданный practically relevant margin на holdout; одновременно recall/coverage и executable netR не должны нарушить заранее заданные non-inferiority bounds. Порог/размер выборки объявить после независимого label-pilot, до holdout; не выбирать постфактум. Показать цену в задержке и все3 P3 states.

### P1-B. Проверить «достаточно ли места до встречной ликвидности», а не считать MTF-картинку фильтром

**Уже есть:** MTF60/240 closed-native liquidity approximation; enrichment намеренно **information-only**, `temporal_scope=post_decision_information_not_contract_A`. Target detector — точка волны4; это не гарантированная исполнимая ликвидность. MTF approximation не равна footprint/order book или Pine security parity.

**Предложение:** только после causal availability записи — отдельная ablation policy, например require adequate risk-normalized room до ближайшей **заранее определённой встречной** активной зоны. Не приравнивать любое касание к плохой сделке, не использовать поздний REST backfill как доступный в прошлом контекст. До формальной спецификации стороны/активности/unknown и независимых labels — только shadow feature.

**Механизм/риск:** близкая встречная зона может ограничивать reward; вместе с тем цена может пробить её, а отбор «нет препятствий» удалить сильные continuation opportunities. Новых доказательств predictive lift нет.

**A/B критерий:** тот же frozen trigger universe, один feature/policy, known/unknown coverage отдельно; изменение labelled FP и FN, achievable netRR и netR с costs на holdout. Unknown не удалять из denominator. Если предложение требует более позднего знания или нарушает latency budget — отклонить независимо от красивого backtest.

### P2. Ретест — проверить как отдельную последовательность, не объявлять восстановлением автора

**Уже есть:** fresh close-cross, local-five, distance/zone/RR; отдельного retest-state в entry path нет. Сохранённый source review описывает текстовый пример local break→«некий ретест»→старшая линия; **универсальная обязательность** и точный wick/touch/close convention не верифицированы AV.

**Предложение:** сначала непрерывный original AV0:10–1:35 видео `3ST1jeb3tI4` с точной разметкой TF/degree/anchors/entry; затем при необходимости формальная продуктовая гипотеза breakout→causal retest→reclaim с expiry/invalidation. Сохранять original breakout, не перерисовывать прошлые входы. Это отдельный arm, не комбинировать со strictP3/новымRR на первом тесте.

**Механизм/риск:** ожидание удержания может отсечь краткие ложные проколы, но ухудшить fill/latency и пропустить движения без ретеста. Поэтому «включить ретест и всё улучшится» не обосновано.

**A/B критерий:** независимые labels самого retest и trade setup, false-break reduction вместе с missed no-retest opportunities, time-to-decision, bid/ask-based fill и netR. Повторять хронологические development/validation/untouched holdout; не оптимизировать условия на этой synthetic матрице.

## 3. Новый эксперимент: что получилось

Preregistration сохранена до запуска в `PREREGISTRATION-RU.md`. Existing fixture `complete_market` генерирует4 constructed snapshots long/short×normal/midnight. Для каждого **настоящие** aggregate→setup_7m→entry_15s исполнялись в отдельных интерпретаторах original/candidate с зависимостями **из соответствующего архива**; прежние signal/setup fields совпали после удаления добавленного trigger_evidence. Detector не stubbed, DEFAULT_RULES не ослаблены. Это4 snapshots, не native Scanner replay.

После frozen trigger построены условные непрерывные CLOSED OHLC пути к0/10/25/50/75% reward, задержки15/60/90/90.001s и издержки0/5/10bps на каждую из двух сторон notional. Это **не запись цен**, не Bybit fee schedule и не исполнение. На них вызывался настоящий `stale_delivery.check`.

Результат:240 scenario rows;180 ELIGIBLE,60 EXPIRED. Из180 eligible **72** имеют hypothetical netRR<1.5; SL/TP touch controls корректно revoked; на90s+1ms все expired. Повтор дал byte-identical JSON SHA256 `18b619865205bada0f4dcf0a684f156318a369a5ba2ef3b7cab5ec6ad55fc700`. Top-level Python sources обоих архивов неизменны до/после. Probe не вызывает network/order/notifier; Python sockets/DNS заблокированы в parent и engine subprocesses, не OS sandbox.

**Наглядный witness:** long trigger entry84.28, SL83.833558, TP99.1, grossRR33.1958. При условной цене91.69 через15s (половина пути кTP, без SL/TP touches) helper оставляет ELIGIBLE, а RR уже0.9432 без costs; при5bps/side —0.9207. Short mirror: entry115.72, SL116.166442, TP100.9, новая108.31, grossRR0.9432.

**Критическая оговорка:** synthetic fixtures намеренно имеют огромный исходныйRR33.2; половина reward — большое движение, не доказанный типичный15s drift. Midnight cases повторяют ту же геометрию, cost/delay rows зависимы. Поэтому72/180 — **не40% рыночных плохих сигналов**, не оценка prevalence/precision и не statistical sample. Cost-only в этих4 positives minRR не пересекает. Отдельный formula unit test показывает только арифметику пограничной grossRR1.5 возможности (entry100, risk0.1, reward0.15): при5bps/side netRR≈0.25 даже без изменения цены; такой near-threshold market/engine signal здесь не наблюдался.

Вывод узкий: current delivery safety отвечает «нет наблюдённого terminal veto в retained prefix», а **не** «этот вход ещё даёт исходный RR по текущей исполнимой цене». Это согласуется с честным текстом UI и не обвинение в неверной реализации опубликованной policy. Синтетика доказывает недостаточность policy для новой цели actionable alerts, не полезность предлагаемого изменения на рынке.

## 4. Что блокирует честный real-stream A/B

Запись с receive/materialization clocks, revision/reset/drop ledger, config/universe, warmup и independent labels не предоставлена. Исторические OHLC её не заменяют. Поэтому preregistered ticket-aware replay из предыдущего `NEXT-EXPERIMENT-RU.md` **не выполнен**; G1–G5 нельзя отметить PASS. Новый harness не расширялся ради числа тестов.

Перед оценкой приоритетов сохранить отдельные request/ticket/prefix/attempt identities, независимый expected-close denominator и корректную old-ticket/new-cache attribution. Superseded counter не равен missed trades. Это уже установленный измерительный prerequisite, не новое доказательство alpha. O1 notifier SQL-fault liveness/O2 durable ACK projection из прошлого checkpoint остаются незакрытыми и должны быть решены до эксплуатационной сертификации; здесь не воспроизводились.

Нужны: immutable recording либо отдельное разрешение read-only recorder; для P0-A также quotes и market metadata с availability. Сначала минимальный30min conformance+warmup, затем отдельный более широкий label/holdout эксперимент. **30минут одного символа не хватит для заявления качества/SLA.** Никаких credentials proxy для этого отчёта не использовалось/не сохранялось.

## 5. Воспроизведение и источники

Скачать архивы GitHub connection на pinned HEAD; распаковать отдельно. Stdlib Python3.15.1:

```sh
python probe_delivery_economics.py --candidate /absolute/candidate/Bybit-Scanner-A-QUEUE-CANDIDATE --original /absolute/original/Bybit-Scanner-MANUAL-MTF --output result.json
python probe_delivery_economics.py --candidate /absolute/candidate/Bybit-Scanner-A-QUEUE-CANDIDATE --original /absolute/original/Bybit-Scanner-MANUAL-MTF --output repeat.json
cmp result.json repeat.json
python -m unittest -v test_delivery_economics
```

`evidence/focused-regression.log`:28focused tests; `formula-tests.log`:5новых; `delivery-economics.json`:полные240rows; `artifact-verification.json`:ZIP/67hash/repeat; `source-linkage.json`:точная provenance. Probe не пишет в archive trees; `dont_write_bytecode` установлен также в engine children.

Pinned code: [engine gates](https://github.com/Vladimir7193/P4/blob/c82b673f916bab066e2db37a25158f2e3cf03346/projects/bybit-scanner/implementation/engine.py#L251-L332), [delivery helper](https://github.com/Vladimir7193/P4/blob/c82b673f916bab066e2db37a25158f2e3cf03346/projects/bybit-scanner/implementation/stale_delivery.py), [enrichment](https://github.com/Vladimir7193/P4/blob/c82b673f916bab066e2db37a25158f2e3cf03346/projects/bybit-scanner/implementation/server.py#L1450-L1525), [notifier](https://github.com/Vladimir7193/P4/blob/c82b673f916bab066e2db37a25158f2e3cf03346/projects/bybit-scanner/implementation/server.py#L1635-L1745). Git blob hashes этих файлов сверены с candidate. `p3_assessment.py` и `mtf_liquidity.py` **не представлены отдельными paths в tree**: читать внутри pinned candidate ZIP; bytes идентичны original ZIP и зафиксированы в source-linkage, не давать несуществующие GitHub source links.

Источник стратегии: https://www.youtube.com/@igor_kripta. В этом run первичный AV заново не проверялся. Сохранённый source review — review доказательности прошлых текстов, не независимая новая верификация автора. Нельзя выдавать рекомендации выше за универсальные правила Андреева.
