# Известность реально запущенной сборки и настроек

Дата: 12.12.2026. Продолжение — только документальная сверка. Тесты, рыночные загрузки, scanner/server не запускались; код, runtime и настройки не менялись.

## Вывод
**Реально запускаемая пользователем сборка и effective config по имеющимся документам неизвестны.** Проверенный аудитором профиль нельзя считать установленной версией пользователя.

**Временной контракт A уже задан пользователем:** для trigger T используются raw candles с close≤T, причем конкретные revisions должны быть usable≤decision D. Это два разных ограничения: закрытие свечи и доступность ее конкретной версии. Дополнительный выбор контракта не требуется. Ранее записанный в handoff/плане запрос выбора A/B на текущем этапе неактуален.

## Подтвержденные факты и источники
1. `REPORT-RU.md`, «Baseline и реально выполненная проверка»: прямо сказано «Реальная установленная пользователем сборка и effective rules не предоставлены». Проверен input commit `7efd6bffc38c67f2346ee84985f675ede8d443e5`, выбранные source/test assets ZIP + 17 файлов `implementation/`, не исторические корневые engine/server GitHub.
2. Там же: ZIP — 11 823 313 bytes, 277 entries, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Это идентификатор аудиторского исходника, не доказательство локально установленного ZIP.
3. `HANDOFF-RU.md`, начало и «Рекомендуемый порядок»: код/настройки/deploy/live в завершенном аудите не менялись; первый шаг — active build + sanitized rules. Документы не свидетельствуют об установке overlay пользователем.
4. `REPORT-RU.md`, Q4: CCI20/pivots2/zone0.30ATR/max-entry1ATR/minRR1.5 и 15s/7m — defaults, их нельзя выдавать за active config или универсальные правила автора.
5. `VALIDATION-PLAN-RU.md`, §0: требуется подтвердить реально запущенный ZIP/commit, sanitized effective config, active rules, timezone/7m anchoring и отдельность manual candidates/baseline; сохранить code/rules/run hashes. Конец документа прямо называет отсутствие active build/config блокером.
6. Текущее поручение пользователя на продолжение, 12.12.2026: контракт A задан; сначала установить фактическую сборку и настройки, без повторного общего аудита и новых тестов до подтверждения.

## Пробелы
- Нет фактического установленного архива либо полного Git SHA с локальным dirty diff; неизвестны entry point и версия примененного patch/overlay.
- Нет effective runtime config и active rules с overrides/выбранным preset; defaults этого не заменяют.
- Не зафиксированы timezone/границы 7m и раздельность baseline/manual candidates.
- Нет журнала сигналов одной фактической сессии с timing; неизвестно, существует ли такой журнал. Если он есть, это дополнительное runtime evidence, но не замена raw revision/usable ledger.
- Revision/usable stream и независимые AV labels нужны для дальнейших этапов, но их не следует добывать новыми запусками до отдельного разрешения.

## Точный запрос недостающих данных
Чтобы продолжить именно с рабочей версией пользователя, запрошены:
1. **Фактический установленный архив** и его версия/имя (SHA256, если уже известен), либо **полный Git SHA, ветка и sanitized dirty diff**, включая сведения о локально добавленных исходниках. Указать, какой файл/ярлык/скрипт реально запускается и применялся ли `observation.patch`/overlay, какой версии. Перед передачей архива или diff удалить секреты и приватные runtime-данные; если безопасно отделить их нельзя, сначала сообщить об этом и согласовать минимальный способ сверки.
2. **Sanitized effective config, активные rules/preset и overrides** именно этой установки, а не только defaults. Не присылать целиком `.env`, базу данных или приватные пресеты. Не включать token, chat ID, proxy URL/логин/пароль, API keys и другие секреты.
3. **Журнал сигналов одной сессии с timing, если уже есть:** UTC/часовой пояс, symbol/TF, trigger close T, decision/evaluation D, persist/send/ACK timestamps и signal/setup ID — только доступные поля. Отсутствующие поля отметить unknown; не выдумывать usable_at из close+grace. Удалить секреты и персональные данные. Новый запуск ради журнала пока не нужен.
4. **Timezone и способ привязки 7m-свечей**, если известны; используются ли manual candidates и отделены ли они от baseline.

Если идентификаторы или effective значения неизвестны, зафиксировать unknown, а не подставлять defaults; затем согласовать минимальное read-only получение информации. Контракт A не запрашивается повторно. Сейчас ничего перезапускать, тестировать или скачивать с рынка не требуется.

## Последующий порядок и ограничения
После подтверждения дальнейшей работы: temporal contract A и смешение срезов ATR/stop/RR → coalescing queue/fresh breakout с сохранением stale-entry защиты → wave anchors/entry по конкретным видео Игоря Андреева `@igor_kripta` → отдельный holdout с комиссиями/spread/slippage и входом после уведомления. Это порядок будущих проверок, не разрешение их запускать.

Не отключать equality/freshness/no-duplicate guards и не включать historical catch-up alerts ради coverage. Operational O1/O2 из REPORT требуют отдельного согласования. Повтор 501 теста или прежней synthetic матрицы не заменяет отсутствующие данные активной установки.

## Источники и checkpoint
Перед docs-only сохранением проверена вершина ветки `tasklet/event-semantics-latency-2026-12-11`: `e5aec5560f51ef3b9fe72060935555f4cb84639b`. В каталоге назначения файла с этим именем не было; существующие документы не заменяются.

Документы прочитаны 12.12.2026; их Git blob SHAs совпадают с перечнем файлов на этом checkpoint:
- [HANDOFF-RU.md](https://github.com/Vladimir7193/P4/blob/e5aec5560f51ef3b9fe72060935555f4cb84639b/projects/bybit-scanner/independent-audit-2026-12-12/HANDOFF-RU.md) — `ee650194f8f3c09b4fabebd739ebedfd044658ef`.
- [REPORT-RU.md](https://github.com/Vladimir7193/P4/blob/e5aec5560f51ef3b9fe72060935555f4cb84639b/projects/bybit-scanner/independent-audit-2026-12-12/REPORT-RU.md) — `b9263a353c1b56e3363717356b7eb75ac8e7d5d1`.
- [VALIDATION-PLAN-RU.md](https://github.com/Vladimir7193/P4/blob/e5aec5560f51ef3b9fe72060935555f4cb84639b/projects/bybit-scanner/independent-audit-2026-12-12/VALIDATION-PLAN-RU.md) — `4a37e68d54930f64ffb6e889cc5b2b368286848b`.

Эта сводка не подтверждает deployment, прибыльность или соответствие авторской стратегии. Содержит только документацию, без секретов и runtime-данных.
