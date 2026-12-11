# Аудит качества сигналов — checkpoint 2026-12-11

**Этап завершён. Итог опубликован commit `d5bebf13cd33d31247caa051ddd226d3df1adc51`. Читать SIGNAL-QUALITY-HANDOFF-2026-12-11-RU.md; текст ниже — ранняя историческая контрольная точка, не актуальный список незавершённого. Свежий full suite 474/1 failure; причина stale test fixture разобрана, production не менялся.**

Новый этап: только анализ/план проверок, **без изменения кода scanner**, main/merge/deploy/live/настроек. Рабочая ветка `tasklet/event-semantics-latency-2026-12-11`. Исходный HEAD `e72022be7d12af2b5ba964467f1961ef21208027`; дерево 395 entries, без truncation. GitHub — основной handoff. Секреты/прокси не используются и не сохраняются.

Прочитаны PROJECT-CONTEXT, RULES-AUDIT, AUTHOR-SOURCES-AUDIT, FINAL-INTEGRATION-G1-G2, MIGRATION-G1-G2 и SAVE-STATUS. G1/G2 уже реализованы; прежние предложения по ним исторические, не новая рекомендация. ZIP SHA256 заново совпал: `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Корневой старый server.py не используется вместо ZIP+implementation overlay.

## Новый фактический прогон

На изолированной копии только top-level Python/Markdown из ZIP + неизменённый current implementation overlay. Никаких preset/settings/data из ZIP. Установлен aiohttp в отдельный venv. Проверен `run_offline_tests.py`: запрещает внешние connect/DNS; loopback разрешён для тестов. Server/start/BAT не запускались.

`run_offline_tests.py test_mtf_snapshot.py`: **17 tests, 1 failure**. Вновь воспроизведён `test_evidence_only_storage_failure_does_not_kill_notification`: фактически revoked, ожидалось sent. Это не новый полный 474-test прогон. Причина ещё исследуется; не объявлять regression или исправленность fallback до проверки fixture/guards. Прежние 474/1 из SAVE-STATUS — отдельный старый результат.

## Продолжение

1. Разделить fixture-invalid revoked и evidence-only fallback: проверить active guards до вызова enrichment, затем повторить fault injection с явно валидными временем/историей; код не менять.
2. Документировать новые causal mechanisms false/late/missed signals с current source:line и сравнением ZIP/overlay: close-vs-line time convention, stale pending signal revalidation, queue head-of-line enrichment, single scan worker/latest snapshot.
3. Отделить доказанный механизм от частоты/влияния на качество (последнее пока неизвестно). Не называть filter улучшением без хронологической оценки.
4. Сохранить воспроизводимые test-only диагностические сценарии, метрики/план без lookahead, финальный session handoff. Никакой торговли/live/новых сетевых вызовов продукта.

Публичный канал ранее изучен ограниченными web-извлечениями, не проверенным аудио/непрерывным графиком. Эти ограничения сохраняются; точные авторские CCI/line/degree/P3 правила не установлены. Доходность, precision/recall и реальная live latency неизвестны.
