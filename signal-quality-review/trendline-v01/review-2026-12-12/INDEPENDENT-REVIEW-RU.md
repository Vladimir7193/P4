# G2: повторная независимая проверка и STOP checkpoint — 12.12.2026

## Точные точки и объём

- Проверенный/code HEAD ветки `scaeeer`: **`73853e11d81652b70378f8490fd808cdd4d3d90c`**.
- Сравнение с `ad0f84f306f0972ccabfc3697a366dd0d9755e1b`: ahead **2**, behind **0**, изменены 10 файлов только в `trendline-v01` (G2 reporting/certificate/tests/docs). Полный diff получен через GitHub connection.
- Прочитаны исходные CODE-PLAN, TEST-PROTOCOL, IMPLEMENTATION-AUTHORIZATION; G1 review с исправлением higher-low и limited acceptance; оба G2 review/checkpoint и сохранённые evidence/results.
- 36 скачанных source/fixture/document blobs независимо сверены с GitHub tree по Git blob SHA-1; SHA-256 записаны в `VERIFIED-SNAPSHOT.json`. Четыре evidence/results файла исключены из этой сверки: runners закономерно переписывают их; rerun evidence сохранён отдельно в этом каталоге.
- Исходный HTML SHA-256: `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`.
- Производственный код, HTML и прежние результаты/документы в GitHub **не изменены**. Эта поставка добавляет только датированные review/probe/evidence/plan файлы. Review probe не добавлен в green runner.

## Воспроизведение

Node **v26.12.1**, из изолированного pinned snapshot:

```
node signal-quality-review/trendline-v01/run-g1.cjs
node signal-quality-review/trendline-v01/run-g2.cjs
```

G1 **7/7 suites, exit 0**. G2 **4/4 suites, exit 0**, включая 213 execution assertions и 237 review checks. Полные stdout и hashes — `G1-RERUN.txt`, `G2-RERUN.txt`, `G1-RERUN-EVIDENCE.json`, `G2-RERUN-EVIDENCE.json`. Это воспроизведение ограниченных синтетических regressions, **не полный G2 GO** и не 450 независимых рыночных наблюдений.

Дополнительный независимый adversarial probe:

```
node signal-quality-review/trendline-v01/review-2026-12-12/independent-probes.cjs
```

Результат **3 PASS / 3 FAIL, exit 1**. Все три FAIL относятся к одному новому пробелу provenance (не к трём разным торговым дефектам). Полные значения — `INDEPENDENT-PROBE-RESULTS.json/.txt`.

## Новый пробел: источник unfilled outside_plan

В исходном default fixture T1 сигналит на64. Заменяем **только следующий бар65** валидным OHLC с open=250, затем в отдельном run open=260; оба выше frozen TP=199.316. Правильное торговое решение в обоих runs — `unfilled/outside_plan`, оно и получается. Но terminal event:

- `eventAt = open65 = 3900000`;
- `index = 64`, `barOpen = 3840000`, `sourceHash` = hash **сигнального** бара64;
- нет attempted-entry index/open/source в payload;
- изменение attempted next-open250→260 не меняет `eventId`; `runId` корректно меняется вместе с dataset hash.

Причина: `research-execution.js:38–47` возвращает unfilled до заполнения `entryIndex/entryOpen`; `compare.cjs`, функция `execution`, использует `x.entryIndex ?? e.index` для source bar. Аналогичный fallback нуждается в проверке для gap/invalid attempted next bar. Missing-next и invalid-plan-at-signal требуют других, явно обозначенных источников.

**Точная квалификация:** это пробел в source/decision provenance и его спецификации, не доказанная ошибка fill/PnL и не потеря run-level dataset integrity. Возможна намеренная трактовка `sourceHash` как trigger-source, но текущий контракт её не документирует и отдельный attempt-source отсутствует. Поэтому нельзя выдавать текущие tests за проверку этой части event-source/ID контракта. Независимый probe требует source именно attempted next-open и изменения ID при изменении этого input; эти новые инварианты должны быть явно согласованы, а не молча объявлены старой спецификацией.

Узкое предлагаемое исправление: отдельные `attemptIndex/attemptTime/attemptOpen` и явно названная ссылка/hash на attempt source (или документированное разделение trigger/decision sources), при этом `entry*` остаются null для неисполненного входа. Для отсутствующего бара — null+reason, не выдуманный bar; для invalid plan на signal — источник signal. Отдельно решить, hash полного OHLC или только доступного next-open projection применим к open-time решению. Сохранить signalIndex для pairing, обновить whitelist/identity version при изменении identity semantics. Нужны новые comparator-level tests outside-plan по raw open и adverse entry fill, prefill-gap и no-next, ID/clock/source association. **В этом checkpoint исправление не реализовано: соответствующий gate остановлен для явного решения.**

## Остальные независимые выводы

- `eventId` отделён от runId/seq, включает schema/version/arm/config/series/leg/type/time/sourceHash/очищенный payload; `setupId` намеренно объединяет native p2 versions одной ноги. В pairing проверяется arm+series+leg и terminal signalIndex, а не произвольный первый outcome по setupId. В generated stream максимум один signal на native leg обеспечивается fired key.
- T1/H1 first-p2 denominators действительно partition eligible→armed/rejected→signal/cancel/active. H0/native считают candidate **versions** и unique native legs отдельно; они не полный first-p2 universe. Aggregate native rejects LONG+SHORT не выдаются за LONG eligible denominator. No-B сохраняется в H0/H1.
- Outcome accounting проверяет signal=fill+unfilled, fill=outcome+unknown+censored. Paired outcome difference использует только both-resolved и собственный netR каждой политики. Остальные ноги видны с null, не исчезают из полного coverage. Проверка отсутствующего resolved grossR независимо повторена: явный `missing_resolved_metric`, не zero-fill.
- Invalid-plan branches, gap-after-fill unknown с netR=null, next-bar missing/gap, resolved-stop и paired own-price examples присутствуют в сохранённом suite. Его runtime результаты подтверждены. Большая часть ожиданий интеграционных тестов всё ещё проверяет один и тот же implementation path; это regression evidence, не внешняя спецификация всех native lifecycle branches.
- `verifyComplete` сверяет manifest/events/summary/counts hashes, manifest identity/runId, JSONL/schema/version/config/seq, event count и отсутствие INCOMPLETE. 24 output open/write/fsync/close сценария и read/unlink/mkdir failures воспроизведены в suite; ошибки sanitized. Certificate — локальная проверка целостности, не подпись, не независимый attest, не durability proof при power loss/OS failure. Tests не оправдывают stronger claim.
- `codeCommit` в fixture (`9cc20c8…`) — **declared_not_verified** и не равен review HEAD; это явно маркируется, а фактические moduleHashes вычисляются из восьми исполняемых source files. Review отдельно сверил source bytes с pinned remote tree. Это не превращает произвольное manifest codeCommit в verified provenance. Тестовые scripts/fixtures hashes находятся в runner evidence, HTML отдельно pinned.
- Delays считаются в bar-clock units; live receive latency отсутствует. MAE/MFE и uncertainty intervals остаются null с reason. Ни bar delays, ни replay/local JSONL не являются live infrastructure.

## Уточнённая матрица T13–T20

| ID | Статус в этом checkpoint | Граница доказательства / остаток |
|---|---|---|
| T13 | Ограниченный synthetic regression PASS | Roundtrip/schema/seq/tail/write/fault/certificate checks повторены. Новый вопрос unfilled event source/identity не покрыт, поэтому не полная семантическая сертификация ledger. Нет live/cloud/crash durability. |
| T14 | Ограниченный synthetic regression PASS | Stable IDs/run separation/config/version/restart/canaries повторены. Unfilled source attribution — отдельный открытый вопрос, metadata strings не secret scanner. |
| T15 | Ограниченный synthetic decision PASS; provenance PARTIAL | Next-open/no retry/missing/gap/outside-plan decision unit checks проходят. Новый end-to-end outside-plan source/ID probe FAIL. Исполненного входа при outside-plan не появляется. |
| T16 | Ограниченный synthetic regression PASS | Frozen plan/cost arithmetic и extreme invalid-plan всех arms; H0 invalid-plan terminal связан с signalIndex. Нет рыночной cost calibration. |
| T17 | Ограниченный synthetic regression PASS | Unit stop/target/both/gaps/costs и entry-stop integration. Stop-first — convention, не факт intrabar order. |
| T18 | Ограниченный synthetic regression PASS | 79/80/81, missing/unknown/censored и gap-after-fill integration. Нет выводов о неизвестных исходах. |
| T19 | **PARTIAL, не закрыт** | Native output parity/versions/denominators/no-B/common execution/paired association повторены. Нужен явный execution-source contract, независимые native lifecycle tables и проверка их branches. Native pre-horizontal rejects не наблюдаются как полный ledger. |
| T20 | **PARTIAL, не закрыт** | Repeat IDs/artifact accounting/paired/descriptive/delay guards подтверждены в пределах suite; новая source provenance ветка открыта. Dependency-aware intervals и MAE/MFE methodology не выбраны/не реализованы. Ни frozen market run, ни holdout validation не выполнены. |

**Решение: G2 остаётся PARTIAL / STOP, G3 не запускать.** Технические suites green не отменяют новые review FAIL и неполную методологию. Следующий шаг — явное решение по provenance repair и предложенному `T19-T20-METHOD-PLAN-RU.md`; не подбирать convention по желаемому исходу.

Ни original HTML, ни G1 core/context не менялись. Видео не изучалось, рыночные API не вызывались, UI/live/Entry/Telegram/внешних отправок/merge не было. Ни улучшение сигналов, ни прибыльность, ни полное соответствие стратегии Игоря Андреева не заявляются.
