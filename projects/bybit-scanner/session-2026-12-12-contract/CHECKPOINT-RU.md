# Продолжение исследования качества — 12.12.2026, 04:48 UTC

Входная ветка `tasklet/event-semantics-latency-2026-12-11`, tree SHA `cccf487043184312d71e8967d09d06f10173dcbd`. Это новый ограниченный исследовательский этап, не новая версия scanner.

## Сначала восстановлен актуальный статус

- Исходный ZIP main скачан через GitHub: 11 823 313 bytes, blob `2152262b8e8d0a6831c939d1db19b0ad70c7a429`. Рабочая архитектура — ZIP + `projects/bybit-scanner/implementation/`, не старые корневые Python-файлы.
- Ранний `CURRENT-INVESTIGATION-CHECKPOINT-RU.md` **не актуальная точка продолжения**: поздняя `READ-ONLY-REVALIDATION-2026-12-12-0321-RU.md` уже сообщает исправленную поставку patch, equality 78/78, исторический suite 501 OK. Здесь этот suite заново не запускался.
- Поздний `session-2026-12-12-e2e/E2E-FINAL-REPORT-RU.md` содержит monotonic controls, 15 synthetic сценариев и 42 узких регрессии. Реальный offline Scanner допускает смешанный горизонт: новая 7м ATR-версия и более ранний 15с trigger. Это прежний результат, не новое открытие и не live частота/торговый ущерб.
- Точная формализация источника остаётся открытой: degree/anchors, обязательность retest/двух линий, завершение setup. `RULE-VERIFICATION-STAGE1-2026-12-12-RU.md` и поздние source recovery checkpoints приоритетнее старых общих предложений.

## Ограниченный следующий результат этой сессии

Не повторять общий аудит, большой suite или прежнее AV acquisition. Подготовить проверяемый **research-only контракт shadow сравнения** trigger-time / decision-time, явно отделив время закрытия бара от фактической доступности данных. Сохранить чистые offline tests и спецификацию без подключения к runtime scanner. Проверить доступные публичные материалы/ранее сохранённые первичные extracts без приписывания универсальных чисел автору.

Никаких production/default/TTL/queue/торговых изменений, live API, Telegram, proxy или сделок. Нужен отдельный выбор пользователя перед внедрением контракта или фильтра. До независимого chronological holdout нет доказанного улучшения precision/recall/PnL.

Прогресс сохраняется отдельно в `projects/bybit-scanner/session-2026-12-12-contract/`, прежние evidence и implementation не перезаписываются. На первом контроле recorded общий расход текущего запроса — 120/380; это не бюджетная цель, остановиться с резервом.

## Итог ограниченного этапа

Читать сначала `REPORT-RU.md`: ranked practical recommendations, source comparison, dual-clock specification и следующий продуктовый выбор. Новый pure research oracle + **15 tests OK**, py_compile OK; Scanner заново не запускался. Read-only adapter проверил старые E2E outputs: 15 cases / 9 signals, 8 event-bound violations в намеренно boundary-focused synthetic матрице, decision-time admissibility всех 9 unknown без полного usable_at ledger. Это не оценка live частоты.

Последний контроль перед финальным сохранением — recorded общий расход 210/380 (округлённый display). Исследование завершено раньше лимита; остаток не расходовать на повтор старых экспериментов. Production/settings/filters/TTL/queue/main/PR/merge/deploy/торговля не менялись. Следующий шаг — **отдельно согласовать контракт и shadow-сбор/replay**, а не внедрять новый фильтр по этой записке.
