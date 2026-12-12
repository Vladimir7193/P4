# G2 — независимо проверенное ограниченное продолжение, 12.12.2026

Основа `ad0f84f306f0972ccabfc3697a366dd0d9755e1b`, первоначальная матрица review опубликована в `fd3bc01e38f6dacd7e8e3bae45ed6356de1dd019`. Действует original authorization G1–G3, но здесь выполнен **только synthetic G2**. **Полный G2 gate НЕ принят; G3 не запускался.**

## Воспроизведение и изменения

```
node signal-quality-review/trendline-v01/run-g1.cjs
node signal-quality-review/trendline-v01/run-g2.cjs
node signal-quality-review/trendline-v01/compare.cjs --manifest signal-quality-review/trendline-v01/fixtures/g2-manifest.json --out /tmp/p4-new-unique-run
node -e "console.log(require('./signal-quality-review/trendline-v01/compare.cjs').verifyComplete('/tmp/p4-new-unique-run'))"
```

На Node v26.12.1: G1 **7/7 exit 0**, расширенный G2 **4/4 exit 0**. Execution — прежние **213 assertions**, дополнительный независимый suite — **237 checks**. Это не 450 независимых статистических наблюдений: это regression assertions на синтетике. G2 runner сохраняет точные hashes/stdout в `G2-TEST-EVIDENCE.json` / `G2-TEST-RESULTS.txt` и по-прежнему маркирует scope PARTIAL.

- `reporting.cjs`: явные first-eligible-leg lifecycle T1/H1; H0/native baseline candidate **versions** и unique native legs отдельно. Проверяется partition кандидатов по signal/cancel/active/native plan reject. Aggregate native rejects LONG+SHORT не становятся LONG denominator.
- По всем eligible legs — paired rows с собственными signal indices/times/status/netR либо null; unmatched/rejected/unknown не исчезают. Paired difference только для both-resolved; отдельно both-eligible/both-signalled и число исключённых исходов. Нет переноса позднего сигнала на ранний fill другой политики.
- Добавлены описательные n/mean/min/median/max gross/net R, bar-clock arming/signal delays. Missing resolved R теперь явная ошибка, **не `??0`**. Uncertainty interval, MAE/MFE и live receive latency остаются null с причиной; они не заменены нулём и не объявлены реализованными.
- Наблюдательный hook `native_plan_rejected` фиксирует терминал original native research observation, не меняя Engine output. Каждый вызов по-прежнему сверяет полный native результат с неинструментированным Engine. Source HTML и decision rules не правились.
- Независимый invalid-plan fixture обнаружил отсутствие `signalIndex` у H0 invalid-plan unfilled terminal: добавлена явная association с исходным сигналом. Новая detector identity version `trendline-offline/0.1-g2.1` отделяет новые IDs от предыдущей версии. Старые ledgers нельзя молча импортировать как новую version.
- `verifyComplete` требует отсутствия INCOMPLETE, хешей **всех четырёх** output artifacts (manifest/events/summary/counts), корректных JSONL/schema/config/seq и runId=hash manifest identity. COMPLETE — integrity certificate локальных артефактов, **не подпись/не доверенный внешний attest**. При ошибке output write/close/fsync/read/unlink/mkdir runCLI возвращает sanitized error и best-effort убирает COMPLETE/восстанавливает INCOMPLETE. Нельзя считать наличие одного COMPLETE достаточным без проверки.
- Manifest теперь явно говорит, что `codeCommit` — заявленная непроверенная provenance, не проверенный exact executed tree. Фактическая идентичность исполняемых файлов — moduleHashes. Добавлены sourceBars/bars/unclosedExcluded и gapCount (bars означает число closed bars). Paths/series labels должны быть несекретными метаданными; whitelist — не универсальный сканер секретов в произвольных строках.

## Финальная матрица T13–T20

6 проверок подтверждены в **ограниченном синтетическом контракте**, 2 остаются частичными; ни один статус не означает проверку любой возможной истории или distributed/live storage.

| ID | Статус после продолжения | Evidence и остаток |
|---|---|---|
| T13 | Подтверждено в synthetic offline scope | Исходный ledger suite + output certificate/hash tamper tests, 24 artifact open/write/fsync/close fault scenarios и read/unlink/mkdir faults. Partial/corrupt tail, short writes, correction/restart сохранены. Облачная долговечность/авария ОС не тестировалась и не обещана. |
| T14 | Подтверждено в synthetic offline scope | Stable ID vs runId/seq, config/version separation, restart/import dedup и секретные canaries. Нет UI clearing/live collector в разрешённой поставке. |
| T15 | Подтверждено в synthetic offline scope | Unit next-open/outside-plan/no retry; comparator signal64→fill65, no-next и gap-before-fill — unfilled с конкретной причиной. |
| T16 | Подтверждено в synthetic offline scope | Ручные plan/cost oracles; новый full OHLC invalid plan: p2=1.9, ATR≈768.493, SL<0. T1/H1 reject59; native H0 signal65→unfilled invalid_plan65 с signalIndex65, не trade и не нулевой outcome. |
| T17 | Подтверждено в synthetic offline scope | Прежние unit SL/TP/both/entry/later/gaps/all-sided costs неизменны; comparator-level observed stop на entry bar65. Intrabar ordering всё ещё неизвестен; stop-first — convention. |
| T18 | Подтверждено в synthetic offline scope | Unit 79/80/81, missing/unknown/censored; comparator gap после fill65: две наблюдаемые holding bars, unknown на close первого post-gap bar67, netR=null, не zero/timeout. |
| T19 | Частично, существенно расширено | No-B/mismatched signals/native output parity/common execution + first-p2 и native-version partitions, replacement fixture с versions>unique legs, 16 seeded ×160-bar integration histories. Не подменено отсутствие native pre-horizontal reject ledger; native candidates — не полный first-p2 universe. Полного независимого перебора native lifecycle не заявляем. |
| T20 | Частично | Детерминированный CLI/IDs/outcomes, dataset counts/gaps, all-artifact certificate, paired outcomes/unmatched/delays/descriptive distribution реализованы. **Статистические интервалы зависимости и MAE/MFE proxy/bounds НЕ реализованы**; null+reason честно отмечают пробел. Нет actual train/holdout run, market dataset/cost validation и research uncertainty. Split-leakage refusal — лишь синтетический guard test, не доказательство чистоты реального holdout. |

## Ручные контрольные точки

- Default: p0=79, p1=141, p2=99; ATR≈3.8324275357544573; SL≈98.61675724642456, TP=199.316. T1 signal64, next-open fill65; короткая история — censored, не timeout. Arming delay от close p2 до confirmation close — 3 bars, signal delay от arming close — 5 bars. Это **не live latency**.
- Invalid fixture — специально экстремальная, не рынок: p0=0.9,p1=10000.1,p2=1.9, SL≈−74.9493. Разные policy lifecycles видны в reject-vs-signal/unfilled, не скрыты matched-only фильтром.
- Both-resolved synthetic extension проверяет разность **собственных** netR T1−H0, и другой signal time каждой политики. Это технический oracle association, не evidence of signal improvement.
- Mean netR при отсутствии resolved outcomes — null. Unknown/censored/unfilled и unavailable excursions/intervals не включаются в среднее как 0.

## Неизменность и следующий шаг

Исходный `bybit-012-scanner-v1.3.0.html` SHA256 остаётся `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`; G1 core/context и их tests не изменялись. Никаких видео, UI, live/Entry/Telegram, API market fetch, внешней рассылки, merge или реальных trades. JSONL/replay — локальная research инфраструктура, не live handler.

G2 остаётся **PARTIAL**. Следующая ответственная работа: независимая проверка нового reporting/certificate code; затем согласованное измерение excursions с OHLC bounds и uncertainty с dependency-aware единицами/тестами. Не выдумывать market результат для закрытия gate. G3 возможен только после frozen пригодных dataset/universe/config/costs/purge/holdout, которых здесь нет. Новые торговые фильтры/пороговая оптимизация не добавлены.
