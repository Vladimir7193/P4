# Независимое causal-ревью P4 / scaeeer — 2026-12-12

## Verdict

**Поведенческая causal-provenance правка подтверждена на проверенных synthetic случаях. Строгая приёмка всего текста causal-контракта — PARTIAL из-за F1 (nullability). G1: технический PASS; G2: PARTIAL / STOP; G3: NOT RUN.** Это не вывод об улучшении сигналов, прибыльности или полном соответствии стратегии Игоря Андреева.

Проверенные code/tests: [`135d85084ebb8bf0fc608c843e22f22a0bad109a`](https://github.com/Vladimir7193/P4/commit/135d85084ebb8bf0fc608c843e22f22a0bad109a). Исходный documentation HEAD: [`8429fe0e0668ebb1186bb0d5dadfae2e4724db9a`](https://github.com/Vladimir7193/P4/commit/8429fe0e0668ebb1186bb0d5dadfae2e4724db9a). Независимые probes/evidence опубликованы [`871cbb21fff3965c8af572c6b3a2a7707fcf6af8`](https://github.com/Vladimir7193/P4/commit/871cbb21fff3965c8af572c6b3a2a7707fcf6af8), все 11 файлов повторно получены с этого SHA и побайтно сверены: [POST-PUBLICATION-VERIFICATION.json](POST-PUBLICATION-VERIFICATION.json). Финальный documentation HEAD — commit, добавляющий этот отчёт; self-SHA здесь намеренно не выдумывается.

## Что независимо проверено

1. Remote в начале совпал с 8429fe0; diff от 135d850 — только SAVE-STOP-FINAL-RU.md. 68 fetched файлов сверены с pinned Git blob SHA; candidate G1/G2 evidence hashes совпали со скачанными байтами. Это связывает ранее опубликованные hashes с code commit, но не превращает декларацию codeCommit из fixture в runtime git-проверку.
2. Causal commit от b3a67cb изменил 18 файлов: runtime только compare.cjs, event-ledger.js, research-execution.js; tests/runner и dated evidence. HTML/native observer/context/core/reporting не изменены этим commit. HTML SHA256: `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`. Не было запуска DOM/live/UI; извлекался только hash-pinned pure Engine.
3. G1 **7/7 exit0**, G2 **6/6 exit0**, Node v26.12.1. Это мой повтор опубликованных suites в disposable copy, не новый независимый oracle сам по себе. Execution213, prior review237, causal59, native181/9 cases воспроизвелись. Оригинальные historical evidence не перезаписаны.
4. Собственный [independent-causal-probes.cjs](independent-causal-probes.cjs): **11 групп, 1072 assertions**, не импортирует авторские test oracles. Независимое canonical SHA256 `{o,t}`; T1 signal64/attempt65, H1/H0 другой waveform signal87/attempt88. Проверены отдельные signalSource/attemptSource; outside-plan source/time/index; null entry при реальной попытке без fill; open mutation меняет ID; future HLC не меняет полный fill/unfilled envelope после исключения runId/seq; signal identity также неизменна. RunId меняется с dataset. Стоп outcome меняется без ретракции fill.
5. Direct-execution: отсутствующий/невалидный signal и отсутствующий next bar не создают attempt; invalid time/open и gap дают explicit attempt, null вычислительные поля, без fill; adverse-fill-only outside-plan; 25 HLC мутаций, включая invalid, не меняют open decision. Invalid HLC после допустимого open даёт unknown с entry retained. Comparator по-прежнему отвергает invalid historical OHLC, поэтому lower-level тесты НЕ доказывают допуск такого dataset в CLI.
6. Собственная аналитическая native геометрия p0=(24,89.9), p1=(40,150.1), p2=(64,109.9), confirmation67, crossover87: clean/expiry/p0 breach/gap, каждый из 105 prefixes. Сохранён uninstrumented Engine parity. Авторская 9-case таблица также повторена, но не выдана за мою независимую таблицу. Это не полный native pre-horizontal rejection ledger.
7. Ledger /2 roundtrip, local restart/idempotence и strict /1 rejection проверены собственным probe плюс fault suites. Не добавлены migration, v1 parser или live exactly-once обещания.

## F1 — точная оговорка, не ошибка PnL

[CAUSAL-CONTRACT.md на code HEAD, L8](https://github.com/Vladimir7193/P4/blob/135d85084ebb8bf0fc608c843e22f22a0bad109a/signal-quality-review/trendline-v01/review-causal-2026-12-12/CAUSAL-CONTRACT.md#L8): **“`entry*` stays null on every unfilled trade; attempt is not a fill.”** L9 требует null для uncomputable time/open/fill. L12 отдельно определяет signal-time invalid-plan H0 как signal-sourced with no attempt.

[compare.cjs L24](https://github.com/Vladimir7193/P4/blob/135d85084ebb8bf0fc608c843e22f22a0bad109a/signal-quality-review/trendline-v01/compare.cjs#L24) в catch invalid_plan обходит executeTrade и создаёт sparse payload. Новый независимый waveform воспроизвёл signal87, eventAt=5280000, sourceKind=closed_bar, signalSource.index=87, attemptSource=null — это корректно. Но **отсутствуют**, а не равны JSON null:

- `entryIndex`, `entryTime`, `entryOpen`, `entryFill`, `entryFee`;
- `attemptIndex`, `attemptTime`, `attemptOpen`, `attemptFill`.

Для entry* это буквальное расхождение с L8. Отсутствие attempt* само по себе согласуется с “no attempt”; L9 не столь явно требует uniform поля для signal-time rejection. Не расширять finding до доказанной ложной попытки/входа. Ветка была sparse и до causal patch; это pre-existing shape, обнаруженный при проверке нового контракта, не регрессия расчёта PnL. [F1-NULLABILITY.json](F1-NULLABILITY.json) хранит actual payload; causal probes PASS означает проверенное поведение, **не** strict nullability PASS.

**Узкий план, только после нового OK:**

- Предпочтительный engineering вариант: uniform explicit null на указанных attempt*/entry* для H0 invalid_plan, отдельный strict equality/roundtrip regression; никакой смены signal/fill/trading rules. Оценить необходимость detector/version separation ДО изменения: null входит в canonical payload и изменит eventId этого rejection, хотя поля уже в whitelist. Не переписывать старые /2 журналы и не обещать одинаковые ID; повторный import старого и нового события иначе может удвоить rejection. Setup identity при прежней версии не меняется, а при bump версии изменится намеренно. Schema bump не назначен автоматически — это отдельное identity compatibility решение.
- Альтернатива с меньшим риском ID/backcompat: явно согласовать optional/absent fields в signal-time invalid_plan и документировать исключение. Нельзя молча читать absent как исполненный fill или объявлять старую строгую формулировку соблюдённой.

Runtime не исправлен. F1 остаётся OPEN до решения пользователя.

## Исторический FAIL сохранён и объяснён

Historical script повторён без правок: **5 PASS / 1 FAIL, exit1**; stdout хранится отдельно. Единственный FAIL требует hash полного OHLC attempted bar. Его разрешено признать устаревшим **только для этой одной expectation**, потому что исходное узкое [authorization L3](https://github.com/Vladimir7193/P4/blob/8429fe0e0668ebb1186bb0d5dadfae2e4724db9a/signal-quality-review/trendline-v01/review-2026-12-12/PROVENANCE-APPROVAL-BUDGET-STOP.md#L3) явно требует timestamp/open, **not future H/L/C**; causal contract L10–L15 закрепляет projection и noninterference. Full OHLC hash на open менялся бы от ещё неизвестных HLC и нарушал бы это разрешение. Мой независимый oracle проверяет {o,t}, changed open и future-HLC отдельно, не просто принимает авторское объяснение.

Тест/FAIL не удалены, expectation не ослаблена ради green. Старое embedded reviewedHead=73853e… и limits в его stdout — исторические подписи скрипта, не head этого запуска и не финальное заключение.

## Остаток и границы

См. [T13-T20-MATRIX-RU.md](T13-T20-MATRIX-RU.md) и [CHECKPOINT-RU.md](CHECKPOINT-RU.md). T19 finite synthetic behavior подтверждено, но нет полного native pre-horizontal rejection accounting и отдельного согласования его принятия как residual limitation. T20 uncertainty estimator/blocking/min-block policy и OHLC MAE/MFE convention не выбраны/не реализованы; frozen market universe/dataset/cost/split/purge/untouched holdout отсутствует, G3 не запускался. Расширять методику по ходу приёмки запрещено.

Нет новых рыночных данных, видео, proxy/secrets, HTML/observation runtime, UI/live/Entry/Telegram, внешних отправок или ордеров. Цифры — тестовые assertions и suites, не качество/рыночная выборка.
