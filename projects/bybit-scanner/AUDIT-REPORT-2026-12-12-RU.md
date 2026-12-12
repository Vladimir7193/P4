# Качество сигналов Bybit scanner — итог аудита 12.12.2026

## Краткий вывод

**Добавлять новые фильтры вслепую сейчас не обосновано.** Главные следующие задачи — измерить пропуски событий и задержку на одном causal universe, проверить операционную надёжность существующей защиты доставки и получить точную авторскую разметку. Доходность, precision/recall и эффект любого нового фильтра на реальном рынке пока не измерены.

В исходном ZIP есть ранее выявленный риск отправки исторического trigger после прохождения stop/target. **В актуальной ветке он уже адресован OBSERVED_PREFIX delivery gate.** В этой сессии текущая реализация и упаковка независимо проверены: **19 focused tests OK, 501 full offline tests OK; clean patch воспроизводит все 78 выбранных assets**. Новых высокоприоритетных дефектов этим ограниченным аудитом не доказано. Это не отсутствие всех ошибок и не готовность к развёртыванию.

## 1. Что именно проверено

- Входной HEAD `d4f794183ba9954caab9a6fa227111a349bcc324`; runtime соответствует ранее сохранённому коду `795e9767f311a5ae885442c61347bffbc69d0cab`. Ранний документ этой сессии сохранён коммитом `9fc52fd1b44031ba411e9508dca21ab7e19c20a1`.
- Оригинал: `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`, 11 823 313 bytes/277 entries, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`.
- Актуальная сборка: выбранные source/test assets ZIP + **17 файлов implementation/**. Исторические корневые файлы GitHub не подменяют эту сборку.
- Новых изменений production/tests/patch/настроек/TTL/очереди/формул нет. Только документы, runner воспроизведения и результаты проверки. Нет server/START/BAT, Bybit/Telegram/proxy/live/торговли/deploy/main/PR/merge.

| Свежая проверка | Результат и границы |
|---|---|
| AST parsing current Python overlay | PASS; не runtime proof |
| Existing stale-delivery focused suite | **19 OK**, 0.223с; synthetic LONG/SHORT, mocked transport |
| Full suite на независимо patched tree | **501 OK**, 12.990с |
| Existing canonical patch | `--batch --fuzz=0 -p1`, exit0; все **78 selected assets** совпали по именам/SHA256 |
| Detector differential против original engine | **PASS**: 1490 entry comparisons (150 positive), 864 setup comparisons, 680 full prefixes, 2 frozen-prefix checks |

Patch SHA256 `61ad653ad982b18da3f9bad570a5ed6fa5d7afc40be0ac280da715762f51bdcf`. Проверялся существующий patch, не строилась его новая версия. Equality относится к source/test/selected research tree, а не ко всему ZIP/установке/settings/data.

Среда: Python3.15.1, aiohttp3.14.5, SQLite3.46.1, Nodev26.12.1. `run_offline_tests.py` запрещает non-loopback Python connect/DNS; допускает loopback fixtures. Это не OS sandbox. До запуска прочитаны тестовые entry points; два subprocess пути — локальный Node test и локальный P3 corpus CLI. Фактических HTTP-доставок нет. Время suite не является latency scanner/SLA.

Доказательства: [manifest](results/audit-2026-12-12/manifest.json), `focused.log`, `full-suite.log`, `patch-verification.json`, `patch-apply.log`, `invariance.json`, `environment.json`, `author-source-check.json`. Воспроизведение: `results/audit-2026-12-12/reproduce.py ZIP PROJECT_DIR NEW_SCRATCH_DIR` в Python environment с aiohttp/Node/patch; входной project брать из проверенного commit. Runner не запускает приложение.

## 2. Матрица выводов: ошибка, контракт или гипотеза

### A. Исторический trigger и защита доставки

**Доказанный факт original ZIP / исправленный текущий риск.** Entry — close прошлой 15с свечи (`implementation/engine.py:307–312`), не актуальный bid/ask или fill. Ранее stale stop/target risk был продемонстрирован synthetic witness. Сейчас `stale_delivery.py:24–82` проверяет frozen entry/stop/target, post-trigger OHLC, inclusive касания, gaps/duplicates/invalid data, исходный TTL90с. Trigger-свеча до своего close не считается post-trigger движением. При касании обоих уровней не придумывается порядок или PnL.

`server.py:1512–1544` сохраняет terminal veto отдельно от optional diagnostics; `:1577–1618` проверяет gate до enrichment и повторно после подготовки сообщения, выполняет conditional pending→sending claim с attempt snapshot. 429 требует нового gate; unknown delivery не повторяется автоматически. Существующие 19 focused tests заново прошли.

**Остаточное ограничение, не новая ошибка:** OBSERVED_PREFIX подтверждает только наблюдённый закрытый prefix и достоверные partial касания. Ненаблюдённый хвост, движение между проверкой и сетевой записью/ACK и исполнимая цена неизвестны. ACK не получение человеком. Manual candidates имеют другой контракт; baseline gate нельзя автоматически считать их торговым подтверждением. Не менять выбранный пользователем режим на STRICT_COVERAGE без отдельного решения.

### B. Latest-only scheduler + fresh-cross: возможны пропуски

**Доказанный механизм кода, неизвестная рыночная частота.** `engine.py:265–291` проверяет последнюю пару closed bars и новый cross наклонной. `server.py:1153–1169` ставит в очередь symbol с dedup, а не immutable каждый close. `:1130–1148` отбрасывает расчёт, если snapshot изменился, и ставит повторный проход. Это полезная защита от устаревшей записи; удалять её ради скорости нельзя.

Если qualifying prefix сменился до обработки, следующий prefix может не иметь fresh cross. Existing accounting (`scan_observation.py:32–69`) уже отмечает superseded/discarded, но первый увиденный latest prefix — baseline; retention4096/process-local/restart/evictions ограничивают denominator. Низкая задержка только записанных сигналов не доказывает полноту. **Delivery gate не исправляет detector coverage.**

Следствие: causal per-close replay — исследовательская альтернатива, не готовая рекомендация включить догоняющие сделки. Старые triggers нельзя выдавать как актуальные entries.

### C. Задержка и overhead

**Подтверждённая архитектура; текущий production bottleneck не измерен.** Один notifier сначала обрабатывает manual candidate, затем baseline (`server.py:1552–1580`). Enrichment до отправки, sync SQLite/telemetry и FIFO hold могут расходовать TTL следующих событий. Конкретный вклад измерять, не выводить из размера кода.

Исторический `results/offline-stage1-2026-12-11/LATEST-HANDOFF-RU.md` уже сообщает synthetic overhead telemetry ON: +~3.67–3.77с CPU/run; schedule p95~89.7–93.8мс против17.7–18.9мс OFF, max loop lag~83.5–92.8мс против0.9–4.6мс. Это **старое сохранённое измерение ограниченной модели**, не новый benchmark и не production SLA; raw per-event samples тогда не сохранялись. Повторять измерение следует только с заранее заданным workload/метриками и актуальной gate-нагрузкой.

### D. Фильтры не равны проверенной авторской стратегии

**Факт реализации, не доказанная торговая ошибка.** `engine.py:12–31` задаёт defaults CCI20, pivots2, zone0.30ATR, stop0.15ATR, max-entry1ATR, minRR1.5, local-five=true, P3-strict=false. Пользовательские runtime settings в этой проверке не читались: defaults не выдаются за фактическую конфигурацию установки.

`engine.py:269–291` строит локальную наклонную по двум подтверждённым однотипным pivots и проецирует на bar-open; `:294–306` применяет distance/zone/stop/target/RR gates. Изменение wing, projection, oscillator, zone или RR без causal labels изменит стратегию; случайное улучшение на старых примерах не подтверждает качество.

MTF liquidity (`mtf_liquidity.py`, оригинальный модуль ZIP) — информационная аннотация, не veto вне зоны. Закрытые 1ч/4ч, pivots10+10, ATR14, дополнительная свеча доступности, ограниченная история600 и approximation TradingView. Это может расходиться с визуальным индикатором, но уже явно задокументировано. Превращать совпадение MTF в обязательный фильтр до ablation нельзя.

## 3. Сопоставление с Игорем Андреевым

Пользователь указал `https://www.youtube.com/@igor_kripta`. Прочитаны существующие `AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md` и его ограничения; прежние транскриптные цитаты не объявляются заново проверенными на слух.

Свежая extraction `https://www.youtube.com/watch?v=fqloAOmIIVk` содержит одновременно 401/error и читаемые title/description/chapters с uploader-link на указанный handle. Название подтверждает **пример 30с+7м**, описание упоминает Фибоначчи/RSI/дивергенции/волны. Раздела Transcript в полученном тексте нет; аудио/кадры не просматривались. Случайные подстроки CCI в URL/рекомендациях не являются свидетельством правил. Полный чужой текст не перепубликуется; hash extraction в evidence.

**Поддерживается на уровне доступных текстовых материалов:** волновой контекст, дивергенции, наклонная, роли разных масштабов и управление сценарием. **Не установлены как универсальные правила автора:** CCI(20), точные anchors/степени, close-vs-wick и момент доступности pivots, 15с/7м, ATR-буферы, minRR1.5, обязательная историческая зона, P3/MTF формулы. Это «не подтверждено», а не «автор этого не использует».

Для fidelity нужны 10–20 положительных и сопоставимые отрицательные непрерывные видеофрагменты с графиком и аудио: symbol/date/exchange, TF и настройки, точные anchors, момент подтверждения, entry/отмена/SL/TP и контекст. Два независимых разметчика, disagreements и unknown отдельно. Доступ к закрытому обучению не предполагается; достаточно разрешённых пользователем материалов. Заголовок ролика не заменяет rulebook.

## 4. Приоритеты улучшений

| Приоритет | Что сделать отдельно после согласования | Критерий результата |
|---|---|---|
| P0 | Зафиксировать проверенную сборку/конфигурацию и экспорт coverage+latency, не менять формулы | Однозначные code/rules/run hashes; closed-prefix timestamps; original trigger и send eligibility раздельно |
| P1 | Bounded offline coverage/latency/retention/overhead с текущим gate; fault cases ACK/DB/cancel/restart/race | Все scheduled/evaluated/superseded/discarded/evicted/unknown учтены; transport outcome не превращается в duplicate; optional telemetry не влияет на eligibility |
| P1 | Проверить fidelity авторских правил на независимых labels | Явные точные правила и unknown, positive/negative cases; no future pivots |
| P2 | Chronological replay и одна заранее выбранная ablation | Одинаковый event universe/издержки, untouched holdout; опубликованы missed/opportunity cost и uncertainty |

Возможные ablations, **не готовые изменения**: bounded per-close evaluation против latest-only, enrichment budget/изоляция, CCI против source-backed oscillator, local-line convention, MTF/P3 как advisory против gate. Исследовать по одной; не оптимизировать десятки параметров до получения правдоподобного бэктеста.

## 5. План исторической проверки

1. **Сначала контракт и гипотеза.** Разделить author fidelity, detector coverage, delivery safety и predictive/executable performance. До данных определить outcome horizon, единицу event/setup, TTL, одна сделка/повторные entries, касания и ambiguity policy. Не считать rejected/unknown проигрышем или отсутствием сигнала.
2. **Causal данные.** Необходимы последовательные 15с inputs с доступностью/continuity и native1м/1ч/4ч; для исполнимости bid/ask/trades и задержка. Если доступны только1м OHLC, нельзя честно восстановить путь15с или порядок SL/TP. Include delisted/new instruments, outages/spreads/разные режимы; universe фиксировать на момент времени, не по сегодняшним выжившим.
3. **Replay каждого закрытого prefix.** Доступность pivot только после правого крыла; не использовать future candles для zone/ATR/divergence. Сохранить immutable event UID/setup ID, rule/code hash и причины всех gates; latest-only сравнить с causal reference на тех же данных без отправки catch-up alerts.
4. **Хронологическое разделение.** Development → validation → untouched holdout, с purge/embargo не меньше горизонта пересекающихся labels/позиций; конкретные даты и размер после оценки доступности/числа независимых setups. Параметры и hypothesis фиксировать до holdout; не tuning по прежним100 candidates.
5. **Исполнимая модель.** Entry не исторический close, а доступная после моделируемой latency котировка/fill с spread/fees/slippage/funding и ограничениями ликвидности. Несколько касаний в одной OHLC без tick path — ambiguous; не выбирать выгодный порядок. Reporting gross и net отдельно.
6. **Метрики совместно.** Coverage относительно доступного causal universe, author-label precision/recall отдельно, eligible→attempt→ACK/unknown, stale-at-attempt, p50/p95/p99 и worst-case задержки, hold/expiry/eviction доли. Для торговли — expectancy/netR/drawdown/turnover, MAE/MFE и доверительные интервалы, кластеризация по symbol/day/setup; число независимых наблюдений, не только количество уведомлений.
7. **Решение заранее.** Минимальный полезный эффект/максимальная допустимая потеря coverage и latency budgets определяются до сравнения; универсальных численных порогов без пользовательского SLA/данных не придумывать. Отрицательный/неопределённый результат сохраняется. Live shadow/deployment только отдельным разрешением.

## 6. Границы результата

Fresh green tests и patch equality снимают узкую неопределённость воспроизводимости текущего кода. Они не подтверждают Windows/browser/install/migration/rollback, полный crash/race proof, exchange corrections/live performance, рыночную частоту synthetic failure modes, полное соответствие автору или доходность. Новых правил/торговых изменений этим аудитом не разрешено и не выполнено.
