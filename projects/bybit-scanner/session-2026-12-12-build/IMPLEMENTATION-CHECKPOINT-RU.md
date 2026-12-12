# Частичный checkpoint реализации — НЕ готовая сборка

12.12.2026. Пользователь разрешил temporal A + safe queue, локальные offline tests и ZIP. Этот checkpoint сохраняет только первый primitive; задача целиком НЕ завершена. Продуктовый Scanner не исправлен, нового готового ZIP нет.

## Полученные inputs
Через GitHub connection получен назначенный исходный `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip` из рабочей ветки. SHA256 проверен: `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`, как в аудите. Фактический repository path — корень (в пользовательском URL main — ref, не каталог).

Собран scratch ZIP source/test assets + ровно 17 `projects/bybit-scanner/implementation/` файлов из checkpoint `fc1e42b7ac2949e5891ef157618defedddd641e4`. Они заменяют соответствующие архивные файлы; hashes перечислены в CHECKPOINT-MANIFEST.json. Исторические root engine/server не использованы. Это audited overlay baseline, не исходный ZIP без изменений. Canonical patch equality в этом продолжении не запускалась; ранее пройденный аудит не выдается за новый прогон.

## Что сделано
Добавлен изолированный `temporal_slice.py`, ПОКА НЕ ИНТЕГРИРОВАННЫЙ в server.py. Выбирает raw close≤T и проверяет конкретную текущую revision по реальному usable monotonic timestamp≤D. Индекс ограничен capacity; unknown/eviction/измененная revision/отсутствующий trigger/clock regression дают TemporalUnknown, а не no-signal. Исторических timestamps не выдумывает, OHLC после рестарта не наделяет provenance. Это bounded current-version index, не полный revision ledger.

14 новых unit tests прошли через существующий run_offline_tests.py (non-loopback DNS/connect запрещены Python guard; не OS sandbox). Протокол в temporal-slice-tests.log. Проверены close boundary, usable cutoff, correction/unknown/eviction, symbol isolation, exact trigger, duplicate ordering, clock errors и повторяемость. Это НЕ Scanner E2E, не ATR/SL/RR integration acceptance и не оценка latency/coverage.

## Что остается — обязательно до поставки
1. Review primitive, затем привязка observe к фактическому validated materialization в put/reconciliation. Прямые присваивания seconds при DB warm, repair/reconnect и clock/process domain должны оставаться unknown/reset; не делать ложную causal сертификацию архива.
2. Атомарно зафиксировать D и raw snapshots на event loop, выбрать A, весь setup/ATR/features/SL/RR считать на выбранных inputs. Не оставлять sync evaluate обходом temporal gate. Сохранить equality/freshness/TTL/claim/dedup, frozen delivery inputs и отдельность manual candidates. Проверить enrichment inputs отдельно, не заявлять закрытое соответствие всему графу зависимостей без трассировки.
3. Queue policy и immutable identity еще НЕ реализованы. Сейчас queue_symbol coalesces по symbol, calculate/evaluate_async используют latest seconds. Определить bounded overload policy без historical catch-up; затем regression fresh qualifying/overload/stale. Нельзя просто убрать equality или дослать старый сигнал.
4. Targeted runtime tests + необходимый canonical regression; прежние 501/19 не считать результатом измененной сборки. Ранний E2E witness заменен controls-версией согласно manifest.
5. Только после integration/tests: clean distributable со всеми runtime assets, reproducible manifest, migration/rollback/launch docs и честный test report. Windows installation/migration/rollback пока не проверены.

O1 notifier SQL-fault liveness и O2 durable ACK projection остаются известными P1 ВНЕ scope по отдельному решению координатора. Не исправлять попутно и не называть поставку live-certified/полностью надежной. Прибыльность и fidelity стратегии не доказаны. RSI/retest/RR thresholds/wave strategy не менялись.

## Бюджет и handoff
Последний измеренный all-thread расход сессии с 05:22:21Z — 284 credits перед написанием primitive; последующие операции добавляют расход. Сохранение частичное из-за согласованного резерва в бюджете 380, не потому что требуемая поставка закончена. Не расширять автоматически без проверки текущего usage.

Локальные inputs и код сохранены в project build-2026-12-12; scratch /tmp не является durable source of truth. Никаких реальных уведомлений, рыночных загрузок, trading, proxy или server.start не запускалось. Секретов в checkpoint нет.
