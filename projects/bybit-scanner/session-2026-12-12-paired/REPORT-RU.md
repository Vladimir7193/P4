# Сравнение без уведомлений — ограниченный synthetic этап

12.12.2026. Пользователь разрешил подготовку сравнения. Номинирован исходный ZIP main; active config не предоставлен. Production/настройки/торговля не менялись.

## Выполнено

`paired_offline.py` запускает настоящий импортированный Scanner: constructor → evaluate_async → calculate_snapshot → evaluate → SQLite. В каждом arm отдельная временная БД и cache. Telegram выключен, manual candidate product выключен, notifier/start/REST/WebSocket не запускаются; внешние connect/DNS запрещены. State вводится прямо в minute/15s snapshots: ingress/finalizer/queue/reconcile этим прогоном **не проверялись**.

Первый pair выполнен для сохранённого implementation overlay, второй — **для Python sources только из номинированного ZIP**, без overlay. Active config неизвестен: используются clean temporary defaults соответствующего source profile. helper `e2e_boundary_controls.py` нужен только для pinned source-only подготовки/проверки hashes; старый E2E целиком не запускается. Никакие settings/private presets/proxy из ZIP не извлекаются.

Два arms на одном фиксированном synthetic boundary:
- current: minutes закрылись не позднее decision D;
- unified_trigger: minutes закрылись не позднее trigger T, версии должны быть доступны к D.

Здесь доступность **задана synthetic assumption**, а не измерена: minutes usable при close, trigger usable T+3000ms; D=T+16000ms. Нет late corrections, source gaps, order ambiguity или полного revision ledger. Это не проверка реального as-of D на бирже. Для неё нужен recorded usable-at/revision stream из будущего согласованного сбора.

## Результат

Оба source profiles дали по одной SQLite signal-записи в каждом arm с delivery=off, runtime_errors=0. T=45 345 000, D=45 361 000. В current последняя setup candle close=45 360 000, в unified=44 940 000. Setup ID, wave anchors, local line, entry и target совпадают; ATR/SL/RR различаются:

| | current | unified_trigger |
|---|---:|---:|
| ATR |1.0457755102040767|1.0696122448979548|
| SL |83.84313367346938|83.83955816326531|
| RR |33.923420277532585|33.64802969189115|

Разница current−unified: ATR −0.023836734693878148, SL +0.0035755102040724296, RR +0.27539058564143204. Assertions проверяют одинаковые anchors и отличающийся SL, отсутствие уведомлений на уровне persisted delivery=off и сохранение event horizon. Числа RR обусловлены старым synthetic fixture, не реалистичным trade sample. Это узкая воспроизводимая иллюстрация чувствительности формул, **не улучшение качества, не live частота, coverage, latency или прибыльность**. Направление/размер разницы не универсальны. Готового production patch нет.

## Воспроизведение

Python + aiohttp/yarl, из корня репозитория:
```
python projects/bybit-scanner/session-2026-12-12-paired/paired_offline.py --repo . --profile archive --output /tmp/archive-pair.json
python projects/bybit-scanner/session-2026-12-12-paired/paired_offline.py --repo . --profile overlay --output /tmp/overlay-pair.json
```
Source ZIP/engine/server hashes проверяются pinned helper. Если они изменились, остановиться и пересмотреть источник, не ослаблять assertion.

## Что необходимо дальше / blocker

1. Active sanitized config и подтверждение реально запущенной сборки: ссылка подтверждает номинированный ZIP, не применённые пользователем настройки.
2. Реальный записанный поток revisions с usable/received time, sequence, generation, clock provenance; один ZIP и OHLC не восстанавливают их.
3. После отдельного разрешения — bounded collector/recorded replay, immutable as-of D selection из `session-2026-12-12-contract`, paired eligibility/SL/RR/coverage+delay metrics. Не отправлять historical catch-up notifications.

До этих inputs meaningful live paired comparison заблокирован; не имитировать его synthetic цифрами. Следующий шаг — получить config и спроектировать разрешённый запись-only collector, не менять сигнальные фильтры. Предыдущий REPORT-RU.md с ranked recommendations остаётся актуален.
