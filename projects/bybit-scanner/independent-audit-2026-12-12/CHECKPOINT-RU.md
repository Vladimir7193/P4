# Независимая сверка качества сигналов — checkpoint 12.12.2026

## Scope
Только аудит/документы/изолированные offline проверки. Продуктовый код, настройки, canonical patch, main, PR, deployment и торговля не меняются.

## Зафиксированные источники
- Входная рабочая ветка `tasklet/event-semantics-latency-2026-12-11`: **7efd6bffc38c67f2346ee84985f675ede8d443e5**.
- main: `b68017914d9ab689445f4c9de274b617609003f4`; ветка на 54 commits впереди, отставания нет.
- Номинированный ZIP `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`: blob `2152262b8e8d0a6831c939d1db19b0ad70c7a429`, 11 823 313 bytes, 277 entries. SHA256 и overlay будут перепроверены независимо.
- Корневые `engine.py/server.py` репозитория не считать текущим scanner: актуальный исследуемый профиль — Python/assets ZIP + `projects/bybit-scanner/implementation/`. Фактическая установленная сборка и active sanitized config пользователя пока неизвестны.

## Уже имеющаяся доказательная база
Есть общий `AUDIT-REPORT-2026-12-12-RU.md` (ранее 501 tests/78 assets), packaging/reconciliation, accounting/ACK fault review, source-rule matrix, E2E boundary controls, dual-clock research oracle и paired synthetic run. Не выдавать их за новые прогоны этой сверки. Последний paired report прямо ограничен synthetic snapshots и не измеряет market precision/PnL/coverage.

## Основные вопросы этой сверки
1. Независимо сравнить ZIP, overlay и canonical patch; проверить безопасные offline entry points до исполнения, воспроизвести релевантные тесты без установки зависимостей, если текущая среда позволяет.
2. Подтвердить code paths по времени, queue/latest-only, frozen inputs, delivery и формулам; отделить уже адресованные риски от открытых контрактов.
3. Сопоставить утверждения об авторе с конкретными сохранёнными источниками/таймкодами; metadata/ASR не объявлять AV-проверкой.
4. Дать конечный ranked audit, validation plan и handoff, не начинать бесконечную оптимизацию.

## Важная временная оговорка
Ранний E2E report описывал строгий вариант availability≤T. Более поздний `session-2026-12-12-contract/REPORT-RU.md` правильно разделяет **рыночный cutoff T** и **knowledge cutoff D**: raw close≤T, version usable≤D, D≥T. Иначе штатная grace для trigger исключает сам trigger. Mixed horizon — не future относительно D; вопрос продуктового смысла и воспроизводимости, не доказанная live потеря.

## Что не обещается
Нет доказанного соответствия полной стратегии автора, real-market frequency, выигрыша precision/winrate/netR, готовности к deploy. Следующий необходимый практический input — версия реально запущенной сборки + sanitized effective rules; реальные usable/revision data отсутствуют.
