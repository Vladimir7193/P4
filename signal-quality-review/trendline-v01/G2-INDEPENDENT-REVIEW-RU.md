# Независимая проверка G2 — исходная точка ad0f84f, 12.12.2026

Прочитаны ORIGINAL CODE-PLAN/TEST-PROTOCOL/IMPLEMENTATION-AUTHORIZATION, G1 review с исправлением higher-low, limited G1 acceptance и G2 partial evidence. HEAD scaeeer совпал с `ad0f84f306f0972ccabfc3697a366dd0d9755e1b`. Scoped snapshot скачан через GitHub connection, исходный HTML не изменялся. До правок повторены G1 **7/7** и G2 **3/3** (213 execution assertions). Это воспроизведение опубликованного partial checkpoint, не полная приёмка G2.

## Матрица до продолжения

«Подтверждено» ниже означает только конкретный синтетический offline контракт, не универсальное доказательство/storage audit.

| ID | Статус | Что подтверждено / что остаётся |
|---|---|---|
| T13 | Частично | Roundtrip/seq/schema/hash/partial-tail/short-write/API fsync failure/correction проверены. CLI-level failures в каждом артефакте и final marker ещё не проверены. |
| T14 | Подтверждено в ограниченном scope | setupId и eventId не зависят от runId/seq; config/version входят в identity; restart/import dedup и canary whitelist проверены. CLI не является live restart collector. Строковые публичные метки/пути нельзя считать secret scanner. |
| T15 | Подтверждено unit; integration частично | next-open, gap/missing/outside-plan и no retry проверены. Нужны дополнительные comparator-level ветви. |
| T16 | Частично | Ручная формула/стоимость проверены; H0 invalid-plan branch и T1/H1 invalid-plan rejection ещё не подтверждены end-to-end. |
| T17 | Подтверждено unit | SL/TP, entry/later bars, stop-first ambiguity, stop/target gap и all-sided costs проверены независимо от Engine tradePlan. |
| T18 | Частично | 79/80/81, gap/unknown/censored unit tests подтверждены; нужны integration gap и terminal event clock. |
| T19 | Частично | Ungated native outputs/parity, no-B, H1 authorization и общий execution есть. Denominators нельзя смешивать: native candidate versions/unique native legs не first-p2 ledger. Нужен полный lifecycle accounting по каждой единице. |
| T20 | Частично | Побайтный повтор CLI/IDs, counts signal→fill/unfilled→outcome/unknown/censored, G3 refusal проверены. Paired outcomes, задержки, распределения/uncertainty, MAE/MFE missing и расширенный dataset/IO accounting ещё не закрыты. Market split/holdout фактически не проверялся: dataset отсутствует. |

## Review comparator / identifiers / manifest

- `eventId` hash исключает runId/seq, включает schema/version/arm/config/series/leg/type/time/source hash и очищенный payload. `setupId` — arm/series/leg/config/version: H0 несколько native p2 versions намеренно делят leg setupId; для анализа нельзя искать «первый outcome по setupId» без signal/version association.
- Run ID — hash нормализованного manifest с точными module/dataset hashes. Входной `codeCommit` сейчас только заявленная provenance-строка: CLI не проверяет её по GitHub. Exact module hashes являются фактическим evidence, нельзя объявлять commit подтверждённым этим полем.
- H0 использует native lifecycle, T1/H1 first eligible p2; `uniqueEligibleLegs` без явного описания единицы может вводить в заблуждение. Native aggregate rejects LONG+SHORT не LONG denominator.
- Comparator подставляет отсутствующий grossR/netR как 0 при mean (`??0`): текущие resolved executions дают finite R, но defensive accounting должен **отказаться** при missing resolved metric, а не маскировать его нулём.
- COMPLETE пишется до удаления INCOMPLETE. При ошибке unlink могут остаться оба marker; строгий reader должен считать такой run неполным. Нужны failpoint tests и проверка всех artifact hashes, не только ledger.
- Нет фактической MAE/MFE: корректный результат — null с причиной, не 0. Нет live receive-time: event/arming delays можно считать по bar clocks, live latency нельзя.

Исходный HTML SHA256 `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`. Границы остаются: только synthetic G2; никаких UI/live/Entry/Telegram, рыночного quality claim, G3 или merge. Продолжение закрывает проверяемые пробелы, не меняет original protocol.
