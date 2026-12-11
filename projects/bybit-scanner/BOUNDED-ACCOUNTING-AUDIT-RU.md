# Новая проверка bounded accounting: вывод для качества сигналов

11.12.2026. Входной code commit: `e4e400ce0570e7fcdcac6a72ffb304d902f0fb2a`; исходный ZIP из main; первый checkpoint этой сессии `5a985006b33e2f13a878f158cb495a364e6d6ce8`. Это узкая новая offline diagnostic, не повтор всего прежнего аудита, не выпуск и не рыночная валидация.

## Итог

Существующий учёт правильно выдержал **проверенный синтетический** 100-symbol сценарий с bounded rows/scopes и явным generation overflow. Новых доказательств «улучшенной доходности» или причины менять торговые фильтры не получено. Практическая дельта: лимит 4096 identities при 100 symbols и одном новом 15с prefix на symbol даёт лишь **около 10 минут 14 секунд** одновременно retained rows, а не многодневный журнал. Поэтому предложение наблюдать 7 дней и сохранить export только перед restart недостаточно для identity-level анализа: требуются регулярное внешнее архивирование с дедупликацией/контролем потерь либо отдельно согласованный устойчивый журнал. Счётчики с начала процесса не восстанавливают evicted identities и исходные causal inputs.

Это ограничение ожидаемой bounded модели, **не обнаруженный сбой retention**. 614.4с — расчёт `4096 / 100 × 15`, не измеренный рыночный интервал и не гарантия. Меняются число активных symbols, rules scopes и поток новых identities — меняется окно. Для редких signals срок сохранности actionability 256 attempts также зависит от частоты; данных для его перевода в минуты нет.

## Что действительно выполнено здесь

Runner: `results/bounded-accounting-2026-12-11/bounded_accounting.py`, output — `results.json`; повтор 8 существующих pure tests — `pure-tests.log`. До import module заблокированы socket connect/connect_ex/DNS. Импортирован только прочитанный `scan_observation.py`, не server/Scanner. Вызовов Bybit/Telegram/proxy нет, установки зависимостей нет. Модуль и production tests не изменялись.

Сценарий: 100 synthetic symbols × 60 последовательных раундов; 1000 retained 15с bars во входе; каждый новый prefix сразу получает started/computed-negative/accepted. Это сжатое вычисление, не 15 минут реального времени, не настоящий async scheduler. Отдельно проверены rule-scope churn на capacity 8 и явный generation-capacity отказ.

| Проверка | Новый фактический результат |
|---|---|
| Unique expected identities | 6000 |
| Retained rows / evicted records | 4096 / 1904 |
| Retained accepted / pending eviction / unmatched updates | 4096 / 0 / 0 |
| Scope map основной проверки | 100 |
| Rule churn: 30 scopes при capacity 8 | 8 scopes/rows retained, 22 scope evictions |
| Generation overflow | Явный RuntimeError, capacity не превышена, failure counter=1 |
| Assertions / существующие pure tests | 9/9 PASS; 8 tests OK |

Один локальный прогон Python 3.15.1/Linux: 6000 register+3 marks за 3.262с; median/p95 одного вызова 0.578/0.786мс; median/p95 последовательного 100-symbol burst 57.470/77.936мс, max 84.708мс; snapshot + JSON 15.446мс, JSON 2 151 496 bytes. RSS peak всего diagnostic process — 35 744 KiB, **не** memory attribution только telemetry. Нельзя переносить эти числа на production latency/SLA: здесь нет настоящего evaluator, notifier, SQLite, network, HTTP export handler или конкурентной нагрузки. Сравнения telemetry on/off на одинаковом Scanner workload не было.

## Привязка к прочитанному текущему коду

Все линии ниже относятся к `projects/bybit-scanner/implementation/` входного commit:

- `scan_observation.py:11–18` — capacity 4096 и 256 attempts; `:32–54` — rule scope, closed-bar eligibility, first-latest baseline и identity; `:55–68` — scope/row eviction. Именно эти пути исполнены runner.
- `scan_observation.py:60–63` — каждый register проходит retained rows, то есть добавляет bounded O(retained) работу. Измерен только один synthetic workload; это не доказательство проблемного live overhead и не разрешение менять реализацию.
- `scan_observation.py:20–30` — generation capacity и reset; `:71–87` — attempts/stages; `:106–117` — process-local export и явные limits. Retained rows и cumulative stage attempts — разные denominators.
- `scan_observation.py:89–104` — actionability по completed retained OHLC; true означает наблюдённый traversal, null не означает «уровень не тронут». Не executable quote/fill.
- `engine.py:265–291` — fresh-cross лишь последней пары закрытых свечей. Latest-only coverage-risk уже доказан прежними scheduler schedules; нынешняя pure diagnostic **не повторяет** эти доказательства и не измеряет его частоту.
- `engine.py:294–305` — max_entry_atr/zone/stop_atr/min_rr являются конкретными кодовыми gates. Без независимых labels нельзя утверждать, что увеличение их строгости улучшит signals или что численные значения принадлежат автору.
- `test_mtf_snapshot.py:157–162,248–259` — смена fixture clock и evidence fault-test; известный red result/объяснение из REASSESSMENT остаются историческими, в этой сессии полный suite не повторён и fixture не исправлена.

## Проверенные факты, старые свидетельства и гипотезы

**Новые факты:** source branch восстановлена, pure tests повторены; описанные 9 capacity assertions и timings получены заново. Исходный module SHA256 `1d172f7a7f125d656651049ad45984233a243317c6410e8623ae1de6074d0130`, runner hash/environment в results. Новых production defects узкая проверка не установила.

**Ранее сохранённые, не повторённые здесь:** post-accounting full suite 482/1; stale-minute fault-test blind spot; неполнота observation.patch; stale historical notification и latest-only missed-prefix schedules. Основа — `REASSESSMENT-2026-12-11-RU.md`, `PREFIX-COVERAGE-AUDIT-2026-12-11-RU.md`, `ACCOUNTING-IMPLEMENTATION-STATUS-RU.md` и их results.

**Гипотезы, требующие данных:** какой из coverage loss/stale-at-attempt/enrichment latency реально доминирует; улучшит ли фильтрация по MTF, pivot wing, CCI, ATR, min RR или freshness прогнозный результат. Нельзя выводить это из нынешних 6000 synthetic negative evaluations.

## Авторские материалы

Новый targeted web search точного handle `@igor_kripta` вернул YouTube listing с 401/error, без rulebook. Не заявляется новый просмотр/прослушивание видео. Прочитан сохранённый `AUTHOR-SOURCES-DELTA-2026-12-11.md`: он явно не заменяет более сильный `AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md` с прежними transcript excerpts и подтверждает только contextual wave/indicator/liquidity framing. Первичные ссылки для продолжения: https://www.youtube.com/@igor_kripta и https://www.youtube.com/watch?v=gomoBuYw8UE ; привязанные исторические posts https://t.me/igorcryptotrader/1654 , https://t.me/igorcryptotrader/1662 , https://t.me/igorcryptotrader/1697 . Их содержимое в этой сессии заново не scraped; это provenance прежнего digest, не новая independent verification. Нет основания назвать scanner точной автоматизацией всех авторских discretionary решений.

## Следующий этап — конкретно и без подмены целей

1. **Сначала исправить проверяемость/поставку, отдельно согласовав изменения.** Test-only valid-minute fixture + assertion фактического достижения injected fault; fresh full offline suite. Полный patch из текущего overlay, clean apply и побайтовая сверка manifest. Не менять expected на revoked и не ослаблять guard ради green. До этого не deploy.
2. **Уточнить observational protocol до сбора статистики.** На уже существующем accounting заранее задать symbols/rules/build, период и coverage universe. Экспортировать и внешне архивировать identity rows чаще retention horizon с запасом, включать process/run/generation и eviction counters, контролировать пропущенные архивные интервалы, дедуплицировать по identity. Не предлагать конкретный polling interval как гарантированно достаточный без верхней границы churn; отдельно измерить overhead exports и authorization. Никаких live запусков без нового разрешения. При необходимости durable sink — отдельное изменение, не уже реализованная функция.
3. **Causal historical validation, а не настройка на победителях.** Сохранить исходные closed 1м/15с inputs с фактической availability/continuity и полным eligible/filtered/missed event universe; raw-data gaps остаются unknown. Заранее зафиксировать baseline и одну ablation, chronological train/validation/untouched holdout, одинаковые costs/fill/exit semantics. Независимые author-fidelity positive/negative labels отделить от trading outcomes. Для executable PnL нужны quotes/spread/fees/slippage/funding, OHLC alone не даёт проверенной цены исполнения; ambiguity stop/target inside bar учитывать явно. Нынешние candidates и synthetic tests не tuning benchmark.
4. **Лишь затем выбрать изменение по измеренному bottleneck.** При coverage loss — bounded causal per-close research replay; при stale-at-attempt — advisory/policy experiment; при enrichment bottleneck — isolation/budget experiment. Не отправлять догоняющие исторические entry как текущий вход и не менять queue/TTL/filters без отдельного решения.

## Handoff / границы

Сохранены этот отчёт, checkpoint, runner, результаты и manifest. Production code/tests/observation.patch, trading rules, queue/TTL, установленная data/settings не изменялись. Main/PR/merge/deploy/server startup/live/trades не выполнялись. Секреты не извлекались и не публиковались. Полная стратегия/precision/recall/PnL/lift не установлены. Этап завершается после первой ограниченной исследовательской части, до пользовательского общего порога; продолжение — после решения о test-only repair и observational validation.
