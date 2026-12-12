# Public BBO capture + executable R/R — результат 12.12.2026

## Итог
Проверена исходная точка; сохранена реальная публичная запись BTCUSDT bid/ask/trades/kline без торговли. Подготовлены проверяемые recorder/replay и shadow executable-RR formula, независимый review и 36 новых controls. **Улучшение точности/прибыли НЕ установлено. Валидный native paired experiment НЕ выполнен.** Production, settings, main и defaults не менялись.

## 1. Baseline verified
- Рабочая ветка до этой работы: `756d4dabbc07beb565d923a0f90ac704f9db108d`. Его delta от `c82b673f916bab066e2db37a25158f2e3cf03346`: ровно12 добавленных docs/checks файлов, без runtime changes. Ветка в целом уже содержала прежние изменения — утверждение «только12» относится ТОЛЬКО к последнему commit, не ко всей ветке против main.
- Original `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`: SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`; изолированно распакован. Candidate rebuilt через branch `prepare_worktree.py` + implementation overlay, не запускался server.
- Повторно PASS:28 focused engine/release/P3 regression и5 formula tests. Старые240 synthetic sensitivity scenarios воспроизведены **byte-identical**, SHA256 `18b619865205bada0f4dcf0a684f156318a369a5ba2ef3b7cab5ec6ad55fc700`:180 eligible,72 eligible ниже minRR. Это policy-contract witness, НЕ72 рыночных false positives, не live replay/результативность.
- Не повторяли весь535-suite без необходимости; не выдаём focused tests за full integration, Windows/endurance/notifier tests.

## 2. Fixed smoke capture и ограничения
До записи сохранён preregistration commit `9a9fa51ebba82d53883f791405e2a635715572d0`. Один BTCUSDT linear, окно **2026-12-12 06:44:50.026641–06:50:50.026641 UTC**,360s, первый60s diagnostic warmup. Фактический старт clocks взят непосредственно ПЕРЕД subscribe send, а не после ACK; это endpoint deviation, окно задним числом не сдвигалось.

| Показатель | Значение |
|---|---:|
| Stored ledger events |3814|
| WS messages, включая ACK/pong |3791|
| L1 BBO snapshots |3074|
| Trade messages / individual trade records |606 /1977|
| Unique trade IDs в записи |1977|
| Kline updates |102|
| Successful subscription ACK |2|
| Detected BBO numeric/update-regression anomalies |0|
| Stored normalized JSONL bytes / chunks |2,952,061 /3|
| Initial closed minute history |999|

**Запись неполна:** первый background process исчез без clean end после~59s. Затем bounded foreground recovery внутри исходного окна, не новое окно по результатам. Explicit gaps:168.709s и32.586s. Второй clean segment завершился до fixed end; финальный recovery/finalizer начался уже после end и НЕ открывал новый stream. Две реальные transport sessions, не три. Никакие gaps не считаются спокойным рынком/нулём missed signals. Запись хранит нормализованные parsed JSON payloads, НЕ оригинальные wire bytes; не-JSON/битые payloads полноценно не сохранены. Stored chunk/payload hashes и seq проверены; это не доказательство upstream completeness.

Значения u/seq сохранены, но их скачки не объявляются потерями: Level1 может повторять snapshot с прежним u; cross-seq — не локальный consecutive counter. Usable timestamp — parsed object готов на входе append, ДО serialization/write, NOT Scanner revision/persistence. Scanner usable всегда null.

Clock evidence: только начальный REST sample, RTT755.731ms; exchange-minus-local offset interval[-124.136,+631.594]ms при явно указанном request/response assumption. Конечного sample нет из-за interrupted path; drift/one-way exchange-to-local latency не измерены. Local wall-minus-monotonic steps>100ms не обнаружены; это не сертификация UTC clock.

## 3. Что replay действительно установил
- Immutable normalized ledger hashes, payload hashes, seq/session/monotonic checks: PASS.
- Two offline repeats: semantic outputs byte-identical после исключения только perf_counter elapsed timing fields; hash и точный exclusion list в `evidence/reproducibility.json`.
- Для default strategy code-reference: минутный trade OHLCV proof прошёл **на одной полной минуте**. Пропущенные15s слоты НЕ дорисовывались. Initial partial minutes исключены, successful ACK обязателен, gap/error/end/reset очищают proof.
- Четыре intra-minute trigger prefixes оценены **после minute-confirm receive**, каждый с minute history<=trigger close и fine prefix<=trigger. Это retrospective post-confirm reference, НЕ native15s availability/finalizer/admission/queue/delivery replay. Удержанная REST история не доказывает native strategy-lookback continuity после reconnect.
- Независимая diagnostic grid исходного окна после warmup:20 closes,4 diagnostic source-proven post-confirm,16 unknown/censored. Grid использует консервативные начальные clock offset bounds + constant-offset assumption; **не native scheduler opportunity denominator и не coverage accuracy metric**.
- Original/candidate: по4 function snapshots, **0 function-positive snapshots**,0 unique frozen signal payloads. Везде причина «Нет корректной пятиволновки7м». Это не доказывает отсутствие сигналов в gaps/unknown участках.
- Native pipeline вообще не запускался: native signals evaluated N=0, native send-vs-executable-RR pairs N=0. Следовательно частота «still-sendable, но плохой текущий RR» на рынке **не оценена**. Existing helper reference hook готов для будущих реальных frozen positives, но здесь ему нечего сравнивать.

## 4. Economics harness
`executable_rr`: long ask / short bid, frozen stop/target, отдельные entry/exit fee notionals, adverse slippage на entry и обоих hypothetical exits. Finite/positive checks, crossed/missing/stale quote veto, directional bracket и net-risk guards; minRR берётся из existing default1.5, не подогнан к записи. Сценарии0/5bps fees per side ×0/2bps adverse slippage per leg — **явные assumptions, НЕ подтверждённый тариф/фактическое исполнение**.

BBO qty записаны, но размер позиции/depth, impact/partials/fill probability не моделируются. Будущий exit bid/ask неизвестен; exit slippage не заменяет реальную exit-spread/funding модель. В production такой helper потребует recheck после всех awaits/enrichment, свежий quote в момент реальной отправки, fail-closed unknown и явное решение по fees/size. Здесь рабочий код не менялся и такой gate не включён.

## 5. Latency — только описательные recorder/harness endpoints
- BBO spread median0.021040bps,p95~0.021046bps,N3074 — только записанный BTCUSDT L1, НЕ ожидаемый торговый cost/profit.
- Local receive-age последнего BBO при market messages: median6.765ms,p95170.926ms,max841.613ms,N708. Это локальная согласованность потока; даже свежий BBO не гарантирует fill и не доказывает точность сигнала.
- Quote interarrival max170.094s включает outage/gap. Нельзя читать эту серию как exchange push SLA; percentile baseline тоже содержит recorder/proxy scheduling.
- receive→append-entry median0.00746ms,p950.03125ms,N3814 — parsed-object-ready, НЕ запись на диск/MTF/end-to-end latency.
- Aggregate+setup elapsed в isolated reference~1.6ms на4 snapshots; entry phase **вообще не вызывал entry_15s**, т.к. setup отсутствовал. perf_counter elapsed не является process CPU, sample4 не performance SLA.
- **Production queue delay, native MTF enrichment delay и notification latency не измерены** (null). Вынос MTF из critical path — по-прежнему proposal, не сделанная оптимизация.

## 6. Tests / review / safety
28 baseline regression +5 formula +36 new harness controls PASS. Новые controls проверяют side/fee/slippage, malformed/crossed/TTL/reset/ID regression, tamper/sequence/session/time integrity, boundary exclusion, ACK, gap clears, no invented slot и frozen future append. Это синтетические code controls, не рыночная валидация. Independent read-only review выявил high boundary/ACK issues; они исправлены и rechecked (36 PASS). `REVIEW-RU.md` содержит dispositions. Future `capture_public.py` v2 подготовлен с bounded receive timeout/out-of-window tagging; **он не использовался для этой записи**, источник первой сессии сохранён `capture_public_v1.py`, второй — `resume_capture_v1.py`; hashes в provenance.

Только public read endpoints, без Bybit auth/trading/account/notifier/server. User-authorized proxy использован runtime-only; credentials/endpoint/HTTP headers не сохранены в документах/ветке. Main остался `b68017914d9ab689445f4c9de274b617609003f4`.

## 7. Следующий осмысленный этап
Не наращивать synthetic «успехи» и не менять thresholds по этой записи. Нужен устойчивый supervised/foreground recorder с kill-safe lifecycle, wire-byte provenance при требовании fidelity, clock samples start/end, заранее заданным достаточно длинным непрерывным warmup+holdout. Затем native ticket-aware G1–G5 conformance; early fail при неполноте, без outcome-selected extension. На actual frozen positives сравнить existing send helper + final send state против executable RR на одинаковых receive-known inputs, считать unknown и missing/negative universe, дедуплицировать события.

Для latency: инструментировать enqueue→admit→worker-start→detector-end→MTF-start/end→final-safety-check→send, связать ticket+prefix+revision и terminal outcome; незавершённые attempts censor. Сначала shadow-only, затем одно A/B изменение после отдельного решения. P3 strict, opposing-liquidity distance, retest — **три отдельные experiments**, без defaults и без новых утверждений о правилах Андреева. Независимые labels/chronological untouched holdout/costs нужны до precision/recall/profit claims.
