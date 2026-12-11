# Handoff нового исследования: 11.12.2026

## Outcome

Расширена прежняя Q2 гипотеза **реальным scheduler/entry unit integration**, не новым пересказом существующего анализа. Установлены два контролируемых расписания, где qualifying one-bar prefix не попадает в baseline: queued supersession до snapshot и in-flight positive discard до acceptance. 6 новых test-only diagnostics OK; независимый read-only reviewer подтвердил корректность узкого вывода и limitations.

Полный отчёт/узкий observational acceptance plan: `PREFIX-COVERAGE-AUDIT-2026-12-11-RU.md`. Runner/output/source hashes/review: `results/prefix-coverage-2026-12-11/`.

Дополнительно чтение реального latency_report показало условный denominator: percentile detection latency строится только по записанным событиям, не покрывает пропущенные prefixes. Поэтому низкий p95 не заменяет coverage accounting. Это не измерение реального p95 и не новый PnL claim.

## Не делалось

Production code/tests/patch/gates/TTL/queue policy не изменены. Main/PR/merge/deploy/live/start server/Bybit/Telegram/proxy/trading не использовались. Секреты не извлекались. Канал автора повторно не исследовался: прежний AUTHOR-SOURCES digest уже устанавливает ограниченную поддержку общей идеи и отсутствие точных universal numerical rules. Полный scanner suite/patch apply/invariance не повторены; прежний известный 474/1 результат остаётся историческим и red fixture не исправлен. Нет precision/recall/доходности/live incident rate.

## Следующее решение

Не запускать production. Самый узкий следующий этап — отдельно согласованный test-only fix stale minute fixture с fault-reached assertion, затем observational coverage patch с identities/terminal accounting/generation/rules provenance, не меняющий результат стратегии. Можно согласовать Q1 actionability metadata отдельно. Bounded causal per-close replay — следующий исследовательский вариант только после оценки coverage/overhead и отдельного решения. Удалять snapshot invalidation или отправлять догоняющие исторические entry как актуальные запрещено этим выводом.

База code/input `31f7a9ca7a689a7368a1c7c8ec673622998c4d5c`; source ZIP SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Первый checkpoint нового этапа `63ff1bd75cee7bbfac791f59c1204669c835726f`. Последующий commit отчёта смотреть в истории рабочей ветки. Работа свёрнута с резервом до порога 380 credits, не с целью исчерпать бюджет.
