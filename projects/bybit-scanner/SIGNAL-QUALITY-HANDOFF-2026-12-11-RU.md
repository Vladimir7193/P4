# Session handoff — качество сигналов, 11.12.2026

## Точный статус

Работа завершена на аналитическом этапе. Код scanner, его production tests, observation.patch, rules, queue, TTL, настройки/данные не изменялись. Только новые Markdown, test-only диагностический runner и результаты. Main/merge/PR/deploy/live Bybit/Telegram/proxy не запускались. Секреты не извлекались/не сохранялись. Источник продолжения — GitHub ветка `tasklet/event-semantics-latency-2026-12-11`, входной code commit `e72022be7d12af2b5ba964467f1961ef21208027`. Первый checkpoint этой сессии `4a76eab69487f92dc407cb4e8028c008a05bca36`.

1. [SIGNAL-QUALITY-ANALYSIS-2026-12-11-RU.md](SIGNAL-QUALITY-ANALYSIS-2026-12-11-RU.md) — новые source-linked причины/доказательства и интерпретации, сравнение ZIP/current.
2. [SIGNAL-QUALITY-VALIDATION-PLAN-RU.md](SIGNAL-QUALITY-VALIDATION-PLAN-RU.md) — no-lookahead data/labels/метрики/эксперименты.
3. `results/signal-quality-2026-12-11/manifest.json` — hashes и результаты. Старые audits/integration reports остаются источником предшествующих работ, не заменяются.

## Реально выполнено здесь

- GitHub tree/HEAD проверены; ZIP SHA256 совпал. Прочитаны существующие audits/handoff, текущие engine/server/manual_timeframes и релевантные fixtures; архивы 213MB целиком не скачивались, скачан только нужный ZIP ~11.8MB.
- Current narrow MTF suite: **17 tests / 1 failure**.
- Current full suite после восстановления нужных не-секретных test assets: **474 tests / 1 failure / 12.689с** (`full-suite-complete-assets.log`). Это новый прогон, не цитата старого SAVE-STATUS.
- Первая попытка full suite на намеренно минимальной extraction: 474 tests, 5 failures/2 errors. Дополнительные 6 проблем — отсутствовавшие HTML/JS/corpus test assets; сохранён отдельный `full-suite-incomplete-assets.log`, не объявляется regression. После добавления исходных assets и current overlay index остался один известный failure.
- Unmodified repository test всё ещё red: `test_evidence_only_storage_failure_does_not_kill_notification`. Причина narrow assertion — stale minute fixture после замены clock. `revoked` корректен для этих данных и случается до fault. В отдельном diagnostic test-only setup при валидных minutes evidence INSERT ABORT → sent + explicit not_stored_observation_failure, без evidence rows. Production guard не ослаблялся, existing expected не менялся.
- Дополнительные synthetic assertions подтверждают отправку historical trigger после stop traversal, потерю fresh-cross при пропуске одного prefix и различие line projection conventions. Нет real market quality/throughput измерений.

## Воспроизведение

Использовать доверенный проверенный ZIP и input commit overlay. В новую изолированную папку копировать только top-level Python files (и для full suite top-level HTML/JS/CJS + `research/p3-cases.json`), затем `implementation/` overlay; не переносить ZIP presets/settings/data. Установить aiohttp в отдельный venv (точные версии этого запуска в manifest). Не запускать server.py/START/BAT. Для полного suite использовать сохранённый `implementation/run_offline_tests.py`, который блокирует внешние sockets/DNS и разрешает loopback тестам. Он запускает unittest и локальный node regression test, не browser/live.

```sh
cd /absolute/isolated/Bybit-Scanner-MANUAL-MTF
python run_offline_tests.py test_mtf_snapshot.py  # ожидается известный red
python run_offline_tests.py                     # 474 / 1 failure в этой сессии
python /path/to/results/signal-quality-2026-12-11/quality_diagnostics.py
```

Для последней команды положить диагностический runner в изолированную папку либо добавить её в PYTHONPATH: imports должны разрешаться к той же доверенной сборке. Runner до imports запрещает любые socket connect/DNS; все Telegram ответы mock, DB/settings только TemporaryDirectory. В результатах слово mock detail «Доставлено» — наследованный fixture string, не реальная доставка; настоящий API не вызывался. JSON-результат и hashes сохранены.

## Приоритет следующей сессии / нерешённое

**Не деплоить.** Отдельно согласовать test-only исправление valid minute fixture с доказательством достижения injected fault; затем fresh full suite и independent fallback/global-DB review. Clean apply последнего observation.patch, invariance, operational 100-pair/burst/retention/export и Windows/browser здесь не повторялись. Старая readiness блокировка остаётся.

Для качества сначала согласовать узкий observational Q1 actionability/Q2 prefix coverage/Q3 latency-budget эксперимент. Не менять фильтры, line formula, pivot wings или TTL «по результатам аудита». Q4 open/close-time convention требует source validation и independent labels. Авторский канал повторно не просматривался: сохранённые публичные источники ограничены посредническим текстом, точные anchors/degree/CCI/P3 правила unknown.

Нет доказанных precision/recall, доходности или обещанного quality lift. Текущие 100 candidates не использованы для tuning. План валидации не выполнен на рынке. По бюджету этап свёрнут с резервом, дальнейших экспериментов без нового решения нет.
