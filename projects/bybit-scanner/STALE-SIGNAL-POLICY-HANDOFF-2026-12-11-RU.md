# Handoff — проект защиты устаревших LONG/SHORT

11.12.2026. **Аналитический этап завершён; правила — предложение до согласования.**

## Точная база

- GitHub `Vladimir7193/P4`, ветка `tasklet/event-semantics-latency-2026-12-11`.
- Фактический HEAD при начале read-only анализа: **`05bd7e8b193cc8f7d87ff83ba1a3fbee56f215ed`**.
- [Ветка](https://github.com/Vladimir7193/P4/tree/tasklet/event-semantics-latency-2026-12-11); [фиксированный input](https://github.com/Vladimir7193/P4/tree/05bd7e8b193cc8f7d87ff83ba1a3fbee56f215ed).
- Сначала прочитаны `projects/bybit-scanner/OFFLINE-STAGE1-HANDOFF-RU.md` и `projects/bybit-scanner/results/offline-stage1-2026-12-11/REPORT-RU.md`. Root `results/offline-stage1-...` не существует на этом HEAD.

## Новый результат

`STALE-SIGNAL-POLICY-PROPOSAL-2026-12-11-RU.md` — исходные факты с path:line, формулы LONG/SHORT stop/target veto, неизвестный порядок внутри свечи, gaps/tail/freshness, машина eligibility, места final gate, retry/DB dedupe/ACK races, отделение telemetry и offline acceptance matrix.

### Ключевые выводы

1. Текущий notifier не запрещает отправку по observed stop/target: actionability best-effort и вызывается уже после `sending`. Это не safety journal.
2. Сам detector достаточно строго отбрасывает изменившийся in-flight snapshot; это **не** гарантия пригодности ранее сохранённого entry во время поздней отправки.
3. DB UNIQUE(symbol,setup_id) запрещает не только повтор одного 15с prefix; не подменять это новой idempotency key или generation/rules hash.
4. Не учитывать high/low trigger свечи до её close как post-entry hit. Пост-trigger S и T в одном OHLC → no-send, порядок unknown, не выбирать удобный исход.
5. Отсутствие observed hit ≠ актуальность до HTTP. Предложены два явных режима: практически ограниченный OBSERVED_PREFIX и строгая блокировка неизвестного хвоста STRICT_COVERAGE. **Пользователь должен выбрать контракт.** Рекомендованный первый bounded вариант — OBSERVED_PREFIX, без обещания исполнимой/актуальной цены; буквальная гарантия требует другого data coverage design и всё равно не устраняет движение после gate.
6. Стоп/цель immutable; повтор 429 проверяет актуальное состояние, но TTL не начинается заново. Unknown acceptance не auto retry. Любой ACK сохраняет факт принятия даже при поздней invalidation.

## Что не сделано

Не изменялись scanner, production tests, observation.patch, entry/stop/target/P3/MTF/formulas, rules/settings/data, очереди/TTL/retry. Не запускались scanner/server, тесты/benchmarks, Bybit/Telegram, proxy, торговля, deployment. Во время анализа GitHub использован только для чтения; последующее сохранение этого handoff и proposal — отдельный документационный commit в рабочую ветку, не реализация правил. Нет изменений main/PR/merge. Старый ZIP и YouTube не исследовались. Секреты не извлекались и не сохранялись. Никаких новых quality/recall/latency результатов нет; stage1 green остаётся историческим synthetic evidence.

## Сохранение в ту же ветку

Документационный checkpoint состоит из двух файлов:

- `projects/bybit-scanner/STALE-SIGNAL-POLICY-PROPOSAL-2026-12-11-RU.md`
- `projects/bybit-scanner/STALE-SIGNAL-POLICY-HANDOFF-2026-12-11-RU.md`

Старые stage1 evidence и исторический PROJECT-CONTEXT не перезаписываются. Статус обоих новых документов — предложение до согласования, не утвержденная спецификация.

Перед документационным commit повторно проверить HEAD: если изменился, различать input SHA анализа и новый parent commit, не приписывать анализ новому коду. Не перезаписывать stage1 evidence или OFFLINE-STAGE1-HANDOFF. Сохранение не означает принятие новых rules. Требование пользователя — рабочие материалы/handoff в этой же ветке; локальный файл не подменяет GitHub commit.

## Следующий шаг

Получить решение пользователя о режиме unknown и изменении delivery. **Не начинать implementation/stage2 автоматически.** После согласования — отдельная bounded задача и offline cases из §10 proposal; production/live/deploy не разрешены. В новой сессии сначала согласовать бюджет, проверить актуальный HEAD и прочитать этот handoff вместе с proposal.
