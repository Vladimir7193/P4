# Handoff: независимая сверка завершена

12.12.2026. Входной код `7efd6bffc38c67f2346ee84985f675ede8d443e5`, docs-only checkpoint `9f801fe41fabe0835263f5a2c3e2ff6d4203bffe`; финальный commit — в истории этой папки. Код/настройки/patch/main/PR/merge/deploy/live не менялись.

## Читать
1. `REPORT-RU.md` — consolidated findings с file/line refs, пределами и актуальностью прежних документов.
2. `VALIDATION-PLAN-RU.md` — следующий измеримый этап.
3. `manifest.json`, `evidence/` — свежие результаты, не только старые отчёты.
4. `SOURCE-EVIDENCE-REVIEW-RU.md` — отдельный document-only review; REPORT дополнительно сверил локаторы с raw saved transcript. Ни один не AV verification.

## Действительно проверено заново
78 assets clean patch equality;501 full+19 focused OK; detector invariance PASS;6 ACK-fault characterization;15 contract oracle tests;15 real-Scanner synthetic E2E cases;archive/overlay paired snapshot comparison. Подробные evidence и environment в manifest. Не складывать counts разных test suites как число независимых рыночных наблюдений.

## Рекомендуемый порядок
1. Active build+sanitized rules и выбор T/D contract A (рекомендация) либо B.
2. Отдельно исправить notifier liveness/durable ACK projection без нарушения no-duplicate guards.
3. Разрешённый bounded revision ledger/paired shadow: coverage+latency+eligibility/SL/RR, не historical alert delivery.
4. Independent AV anchors/degree/entry labels; затем одна preregistered trading ablation и untouched executable holdout.

**Не делать:** убирать equality/stale guards, включать catch-up входы, обещать winrate, объявлять CCI/RSI/retest обязательным правилом автора, повторять общий аудит без новых inputs. Наличие P3 старшей линии учтено. Старые missing-patch findings superseded equality; старое «новых P1 нет» superseded поздними ACK faults; availability≤T superseded close≤T/usable≤D.

## Воспроизведение
Использовать ZIP по SHA256 из manifest и project assets из входного commit; не исторические root engine/server. Точные существующие runners/commands перечислены в `manifest.json`; сначала review, isolated scratch, без settings/data/private presets. Нужны Python с aiohttp/yarl, Node и patch. Python network guard не OS sandbox. ACK characterization test копировать в отдельный scratch **после** canonical suite, чтобы не менять count501. Не запускать START/BAT/server.start.

Recorded agent-wide usage checkpoint этой новой задачи:284 credits за04:58:21Z–05:03:00Z; последующее документирование/сохранение добавляет расход. Это не точный автоматический cutoff380. Работа сохранена раньше, эксперименты остановлены; продолжение требует решения/данных, не расходования остатка.
