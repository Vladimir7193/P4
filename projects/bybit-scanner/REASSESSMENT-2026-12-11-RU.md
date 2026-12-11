# Повторная проверка текущего состояния: качество сигналов

11.12.2026. Стартовая точка `7dcedc15717f23ba3eb889bd4a78d0b6cad1b828`, ветка `tasklet/event-semantics-latency-2026-12-11`. Это новый read-only аудит + документы, не изменение торговых правил, не deployment и не торговый результат.

## Первый checkpoint

Инвентаризация: исходный ZIP — 277 entries, 11 823 313 bytes; SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Canonical source = внутренняя папка `Bybit-Scanner-MANUAL-MTF` + `projects/bybit-scanner/implementation/` overlay, не исторические корневые server/engine.

Найдены обширные уже сохранённые аудиты правил, источников, signal quality и scheduler prefix coverage. Их выводы не выдаются за новые открытия. Важная актуализация: `ACCOUNTING-IMPLEMENTATION-STATUS-RU.md` новее `SIGNAL-QUALITY-HANDOFF`/`RESUME-HANDOFF`: bounded process-local Q1 actionability/Q2 prefix accounting **уже реализован**, но исходные notification/scheduling механизмы не изменены. Предлагать «впервые добавить учёт» как следующий этап неверно.

Текущая задача: сверить фактический overlay, выполнить свежую безопасную offline-проверку, выявить дельту/остаточные риски и составить единый приоритетный план. Исходные production-файлы, tests, patch, gates, очередь/TTL/notification policy не меняются. Сетевые Bybit/Telegram/proxy вызовы и старт scanner исключены. Текущий архив/overlay в изолированной папке не содержат перенесённых settings/data/private presets. Секреты не используются и не публикуются.

### Уже известное, не новая статистика

- Q1: исторический baseline trigger может быть отправлен после stop traversal; новый учёт только наблюдает это.
- Q2: latest-only scheduling + one-bar fresh-cross допускает пропуск qualifying prefix до вычисления либо до принятия результата; шесть прежних synthetic schedules это демонстрируют, но не устанавливают частоту в рынке.
- Q3: informational MTF enrichment и sync evidence work находятся перед отправкой в одном notifier; live p95/p99/overhead неизвестны.
- Q4/Q5: convention bar-open projection и causal right-wing pivot confirmation — кодовые факты, не автоматически ошибки/основание менять формулы.
- Нет авторски подтверждённых численных правил/независимых labels и executable-price данных. Precision/recall/PnL/quality lift неизвестны.
- Последний полный **исторический** suite: 474 / 1 failure до accounting v1. Accounting v1 отдельно имеет 8 pure + 7 scheduler tests; полный post-accounting suite/patch completeness ещё не подтверждены. Далее записывается только реально выполненная новая проверка.
