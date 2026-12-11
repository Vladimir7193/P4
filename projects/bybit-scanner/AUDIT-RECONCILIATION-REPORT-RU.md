# Качество сигналов: актуальная сверка и приоритеты

11.12.2026. Проверен input commit `bb0bc720faa10f6466e29fb9eaf475532ccfd70c`, ветка `tasklet/event-semantics-latency-2026-12-11`. Это аудит и offline-проверка, не выпуск и не доказательство доходности.

## Главное изменение статуса

Прежние аудиты уже подробно выявили инженерные причины и ограничения методики; они не повторяются как новые открытия. **Сохранённый test-only repair теперь независимо повторно проверен: canonical overlay проходит 482 tests OK.** Старые handoff с 482/1 или неподтверждённым full suite больше не описывают результат этой проверки. При этом **штатный observation.patch всё ещё неполон/устарел**, поэтому «зелёные тесты» не означают готовую воспроизводимую поставку.

Production-код, canonical tests, observation.patch, формулы, guards, очередь, TTL, настройки и данные не изменялись. Никаких main/PR/merge/deploy/Bybit/Telegram/proxy/торговли. Все send в диагностике — mock, `sent` означает только результат заглушки.

## Проверенная база и результаты

ZIP скачан через GitHub с input commit, 11 823 313 bytes, 277 entries, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Использованы только top-level source assets и `research/p3-cases.json`, плюс 14 current implementation files. Settings/data/presets из ZIP не извлекались в тестовые деревья. Исторический корневой код repo не подменял scanner ZIP.

| Новая проверка | Фактический результат |
|---|---|
| Focused current MTF suite | **17 OK**, 0.434с |
| Полный current offline suite | **482 OK**, 12.328с, без clock offsets |
| Engine differential против original ZIP | **PASS**: 1490 entry comparisons, 150 positive; 864 setup; 680 full prefixes; 2 frozen-prefix |
| Actual-method scheduler/accounting harness | **7 OK**, 0.026с; AST-extracted методы, не end-to-end/load |
| Current historical-trigger + fresh-cross/projection diagnostics | Assertions PASS, подробности ниже |
| Штатный canonical patch | `patch --fuzz=0 -p1` exit 0, но **4 mismatch** с overlay |

Среда Python 3.13.5, aiohttp 3.13.3, SQLite 3.46.1, Node v26.12.1. Системный Python 3.15.1 не имел aiohttp; сам suite выполнялся в отдельном venv. Offline runner запрещает внешние Python sockets/DNS и допускает loopback fixtures. Проверены два subprocess path: локальный Node regression test и локальный P3 corpus CLI; Python monkeypatch не является OS-level network sandbox. Server main/START не запускались.

Evidence: [results/reconciliation-2026-12-11/manifest.json](results/reconciliation-2026-12-11/manifest.json), `focused.log`, `full-suite.log`, `invariance.json`, `scheduler.json`, `quality.json`, `canonical-patch-verification.json`. Все hashes входных overlay файлов сохранены. `reproduce.py` восстанавливает выбранные source assets, tests/invariance/scheduler и canonical patch comparison в новом пустом каталоге; `recheck_quality.py` воспроизводит два узких quality cases с прежним diagnostic definitions file и PYTHONPATH на current дерево.

## Что именно вызывает ложные/поздние впечатления от сигналов

Ниже инженерные факты и synthetic witnesses, **не частота проблем на реальном рынке** и не утверждение, что каждая убыточная сделка — ошибка программы.

### Q1. Исторический триггер не равен актуальному входу

- `implementation/engine.py:307–309`: entry — close завершённой 15с свечи; это не bid/ask/fill на момент уведомления.
- `implementation/server.py:1510–1532`: есть 90с TTL, enable/P3/revocation checks; после них нет общего запрета по уже пройденному stop/target. `:1551–1552` пишет observational actionability и вызывает send, а не новый rejection.
- Свежий controlled example: trigger close 97.0, stop 93.45; следующая закрытая свеча low 92.45, close 92.95; age 18с; notifier вызвал mock Telegram один раз и получил `sent`. Это повторяет прежний вывод на current code, не реальный incident.
- `implementation/scan_observation.py:89–104`: новый учёт уже замечает наблюдённое пересечение stop/target, но не меняет policy; null — unknown, не «цена не касалась».

**Приоритет:** отдельно согласовать исследование stale-at-attempt доли и затем advisory/policy experiment. Не превращать observational поле в фильтр без заранее заданных правил и replay сравнения. Сам факт исторического события может быть корректен, но выдавать его как исполнимый вход сейчас неверно; нынешний текст уведомления уже содержит предупреждение (`server.py:1535–1547`).

### Q2. Односвечный fresh-cross + latest-only scheduler допускают пропуски

- `engine.py:265–291` проверяет только последнюю пару closed bars и требует новый cross. В fixture qualifying prefix даёт entry, следующий prefix уже нет.
- `server.py:1136–1152`: очередь хранит symbol с dedup, snapshot берётся при начале обработки. `:1113–1131`: изменившийся snapshot после compute отбрасывается и назначается пересчёт. Эти guards защищают от устаревшей записи, их удалять нельзя.
- Свежие 7 scheduler tests повторяют controlled supersession/discard accounting и failure isolation. Scope — реальные AST-extracted методы + actual entry formula/SQLite с synthetic setup и mocks, не полная работа exchange stream.
- `scan_observation.py:32–69,106–117`: accounting v1 **уже есть**, но первый observed latest prefix задаёт baseline, capacity 4096, данные process-local, restart/eviction ограничивают denominator. Это не полный universe всех биржевых closes и не causal replay.

**Приоритет:** сначала bounded burst/retention/overhead/coverage validation на существующем учёте; если обнаружен существенный loss, отдельно исследовать causal per-close replay. Не отправлять догоняющие исторические triggers как актуальные сделки. Низкий conditional latency p95 по записанным events сам по себе не доказывает coverage.

### Q3. Работа перед отправкой может увеличить задержку

`server.py:1495–1520` — один notifier вызывает manual candidate path, затем обрабатывает baseline; enrichment ожидается до send. Sync evidence/SQLite и MTF enrichment — потенциальный вклад, но реальная длительность и bottleneck не измерены. Synthetic unit runtime не заменяет p95/p99 под 100-symbol/burst нагрузкой.

**Приоритет:** измерять detection→enrichment→attempt→ACK отдельно и вместе с coverage/unknown; лишь после данных сравнивать latency budget/изоляцию enrichment. ACK не доставка человеку и не исполнение.

### Q4. Формулы и подтверждение структуры: факт кода, не доказанная ошибка

`engine.py:269–289` использует подтверждённые pivots и проекцию наклонной на bar-open timestamps. Controlled pair показывает различие open/close projection conventions, но не устанавливает правильную авторскую конвенцию. `:294–306` содержит ATR/zone/RR/stop/target gates. Изменение wing/line convention/CCI/ATR/RR/P3 без labels может просто переопределить стратегию и добавить lookahead.

## Источники Игоря Андреева: что подтверждено и что нет

Существующие [AUTHOR-SOURCES-AUDIT](AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md), [AUTHOR-SOURCES-DELTA](AUTHOR-SOURCES-DELTA-2026-12-11.md) и [YOUTUBE-SOURCE-CODE-MATRIX](YOUTUBE-SOURCE-CODE-MATRIX-RU.md) сохраняют provenance и ограничения. Общая идея waves/divergence/наклонная/контекст/ликвидность поддерживается ранее извлечёнными материалами; точная эквивалентность scanner методике не установлена.

В этой итерации заново получена web extraction https://www.youtube.com/watch?v=fqloAOmIIVk : uploader link ведёт на указанный `@igor_kripta`, название прямо упоминает 30с+7м, описание — RSI/divergences/waves. Извлечение одновременно содержит malformed-page error marker и readable content; оно не является проверкой аудио/кадра. Прежние точные цитаты о пяти волнах/наклонной в новом extraction **не переудостоверены**. Hash и matches сохранены в `source-check.json`; полный чужой transcript не публикуется.

Не установлены универсальные CCI(20), ATR offsets, min_rr=1.5, обязательная wick/body zone, 15с/7м схема, anchors/degree classifier, P3/MTF liquidity formulas. Это «не подтверждено доступными доказательствами», не «автор этого не использует». Нужны positive+negative непрерывные видеофрагменты с графиком/аудио, anchors, доступностью pivots, trigger и отменой, независимая разметка. Заголовок 30с/7м не доказывает эквивалентность 15с/7м.

## Приоритеты и критерии следующего шага

1. **P0 — упаковка, не торговая оптимизация.** В отдельном согласованном этапе пересобрать полный canonical patch. Текущий clean apply даёт другой server/test_mtf_snapshot и не создаёт scan_observation/test_scan_observation. Acceptance: apply `--fuzz=0`, SHA equality всех 14 overlay files и неизменность non-overlay assets; fresh focused/full tests на результате применения. В этой итерации patch не заменялся.
2. **P1 — observational operational validation.** Использовать уже реализованный accounting; offline 100-symbol/burst/retention/failure isolation + измерение memory/event-loop overhead. Затем только по отдельному разрешению live shadow с raw causal inputs, run/rules hashes, continuity и exports до restart. Acceptance: исходные baseline/guards неизменны; unique identities и terminal/evicted/unknown отдельно; latency и coverage одновременно; пороги заранее, не post-hoc.
3. **P2 — fidelity и predictive quality раздельно.** Сначала независимые author/source labels. Затем chronological validation/untouched holdout, одна заранее выбранная ablation, одинаковый event universe, executable quotes/fill rules/fees/slippage/funding. Не tuning по прежним 100 candidates, не подбор по выигрышным историям.

Статический аудит и synthetic tests не определяют precision/recall/PnL, не дают обещанного uplift. Windows/browser/live reconnect/100-pair нагрузка/SQLite operational migration и rollback здесь не проверены. Full green suite снимает узкую прежнюю test-uncertainty, но не эти ограничения и не packaging blocker.
