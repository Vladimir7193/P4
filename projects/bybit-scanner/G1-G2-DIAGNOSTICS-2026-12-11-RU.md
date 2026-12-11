# G1/G2: новые offline-проверки и безопасный прототип

11.12.2026. Исходное состояние ветки: `dabbb9f742d9693eb4c0820b0a96fb09ba255049`.
Исходный ZIP SHA256 проверен: `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`.
Не менялись production overlay, исходный ZIP, trading rules, численная reference,
P3/MTF formulas, очереди, SQLite schema, API/UI, main, PR, deployment и live.

## Новое, проверенное в этом этапе

**25 новых тестов OK**: `results/g1g2-2026-12-11/diagnostic-tests.log`.
Python 3.15.1; network-denying runner. Тесты исполняют без изменения AST трёх
методов Scanner: `record_manual_candidate`, `freeze_event`,
`_enrich_notification_liquidity`. Для них создан минимальный in-memory SQLite
harness; server.py не импортируется, Scanner не создаётся/не запускается.
SHA исходных методов и MTF-модуля: `diagnostic-report.json`.
Это method-level, **не** проверка всего Scanner, API/UI или доставки.
Прежние 457 full / 35 pure tests относятся к прежним checkpoint, не к этому прогону.

### G1: неоднозначность цены/времени воспроизведена

Свежая непрерывная 1м история, синтетический момент 00:15:03 UTC:

| Что | Close time | Close price |
|---|---|---|
| Последняя закрытая 1м, фактическая MTF reference | 00:15:00 | 90 |
| Последняя полная агрегированная 7м | 00:14:00 | 100 |

Неизменённый producer сохраняет `mtf_reference_price=90`, а freeze —
`observed_times.bar_close_at=00:14:00`. Таким образом, объединять цену MTF с
единственным имеющимся bar_close как одну опорную свечу неправильно.
Native 15/60/120/240м fixtures дают одну и ту же опорную свечу цены и времени.

**Новый edge case:** при `anchor_7m=utc_day` агрегатор намеренно пропускает
короткий конец суток. Последняя полная свеча закрывается в 23:55, следующая —
в 00:07. В 00:06 цена последней закрытой 1м относится к моменту на **11 минут**
позже последнего полного 7м close. Это не «11 минут задержки сканера» и не
основание менять anchor: это разные временные опоры. При epoch anchor этого
конкретного reset нет. 11 минут — проверенный непрерывный synthetic boundary,
не универсальный предел при разрывах истории. Тест с <7 минутами и без полного
bucket сохраняет unknown bar_close, а не выдумывает его по 1м.

### G2: недостаточность frozen prefix доказана контрпримером

В двух исполнениях одинаковы candidate, detection/as_of, reference price,
rules, все frozen 1м и `input_prefix_hash`. У manual candidate `bars15=[]`.
В первом MTF `in_zone`, во втором добавлена только закрытая 15с свеча с
инвалидацией зоны и MTF `outside`. Эта свеча участвует в enrichment, но не
попала в frozen candidate prefix. Второй отдельный тест меняет только native
1ч history: prefix также одинаков, результат различен.

Следовательно, prefix недостаточен для уникального replay MTF. Это не
доказательство ошибочного расчёта или изменения фильтра. Отсутствующие native
истории при session=None дают **unavailable**, не outside. Реальный caller
исключает незакрытые recent 15с; future native bars фильтруются. Повторный
enrichment уже записанного результата не пересчитывается.

## Проверенное улучшение: отдельный research replay artifact

`diagnostics/g1g2/mtf_replay.py` сохраняет **точные аргументы вызова** MTF:
native histories в исходном порядке, recent_bars в исходном порядке, цену,
direction, as_of, algorithm SHA256; JSON snapshot с integrity hash. Тесты
включают round trip, обе стороны, grace boundary, invalid/missing/duplicate/
reversed data, tagged NaN, tamper/code/schema rejection. В сохранённых
`baseline-snapshot.json` и `changed-recent-15s-snapshot.json` replay возвращает
исходные status/matches/reason/price/as_of без новых запросов.

Это **не интегрировано** в Scanner, SQLite, evidence-export, UI или patch.
Hash доказывает целостность в рамках snapshot, а не истинность происхождения
или время исторической доступности. Caller metadata reference/acquisition
не удостоверяется. Прототип replay принимает доверенные исследовательские
artifacts, не является hardened parser для произвольных внешних JSON.
Закрытость recent нельзя вывести из Candle: источник/длительность должна
фиксироваться у producer отдельно. Объём не используется MTF, поэтому v не
сохраняется. Поддерживаемый контракт histories: ключи только целые TF (не строковые); иначе capture
отклоняется, а не молча меняет аргументы. SHA модуля проверяется по фактически
импортированному файлу при capture/replay; это не аттестация целостности процесса
или защита от monkeypatch внутри скомпрометированного Python.
Operational timeout/fetch failure сгенерированного wrapper reason
не воспроизводится формулой и требует отдельного outcome evidence.

Synthetic размер canonical JSON: 80 bars каждого native TF без recent —
8032 bytes; 600+600 native и 3000 recent — 322114 bytes. Все сценарии — в
`diagnostic-report.json`. Gzip на повторяющихся synthetic ценах чрезмерно
оптимистичен; не прогноз диска. Размер умножается на число событий без dedup,
не включает SQLite pages/index/WAL, source-duration metadata и operational
outcomes. **Ни SQLite write latency, ни live overhead здесь не измерялись.**

## Следующий узкий product gate — отдельно согласовать

Рекомендуется observational G1+G2, без изменения reference и signal gates:

1. Раздельные `setup_timeframe_m`, `setup_last_complete_bar_close_at`,
   `mtf_reference.{price,timeframe_m,bar_open_at,bar_close_at,basis,captured_at}`.
   Для legacy неизвестное остаётся null, не достраивается из соседних полей.
   Само имя setup_last_complete относится к последнему полному bar входа,
   не к wave5 extremum/confirmation: их времена остаются раздельными.
2. Отдельный immutable assessment input ID/hash, atomic snapshot результата
   и фактически переданных native+recent входов в момент assessment. Сохранить
   source/duration каждого recent, порядок, as_of/grace, code/schema версии,
   источник cache/fetch/none и наблюдаемое acquisition time. Не называть позже
   загруженную историю доказанно доступной при detection. Не добавлять fetch.
3. Расчётный unavailable отделить от timeout/fetch-unavailable. Нельзя выдавать
   replay из пустой истории за воспроизведение сетевого timeout. Failure outcome
   и частичные входы/отсутствие входов сохранять честно.
4. Перед интеграцией — migration/backup/rollback plan, bounded storage/retention,
   benchmark SQLite/WAL/hash overhead на репрезентативных данных. Dedup должен
   сохранять точный immutable input, не ссылаться на изменяемый cache.
5. Acceptance: прежние поля/MTF labels/eligibility/queue/TTL/retry invariant;
   API/evidence-export/UI явно различают опоры; атомарный restart/crash replay;
   полный offline suite и invariance, legacy null, open/future exclusions,
   unavailable vs outside. Изменение торговых правил или самой цены reference
   требует отдельного решения и сравнительной исторической проверки.

Качество сигналов, соответствие точным правилам автора, precision/recall,
доходность и live latency **не проверены и не улучшены доказанно**. Этот этап
улучшает исследовательскую воспроизводимость и выявляет неоднозначность
семантики; не выпускает торговое улучшение.

## Воспроизведение

Изолированный ZIP+overlay готовить прежним `prepare_worktree.py`, затем:

```sh
python diagnostics/g1g2/run_diagnostics.py /absolute/isolated/Bybit-Scanner-MANUAL-MTF
SCANNER_ISOLATED_ROOT=/absolute/isolated/Bybit-Scanner-MANUAL-MTF \
G1G2_RESULTS=/absolute/research/results/g1g2-2026-12-11 \
PYTHONPATH=/absolute/isolated/Bybit-Scanner-MANUAL-MTF \
python diagnostics/g1g2/build_report.py
```

Не запускать server.py/START/BAT/live и не заменять установленную data/settings.

## Bounded review и исправления

Независимый review подтвердил soundness G1/G2 контрпримеров в заявленном scope;
high-severity ошибок не найдено. Исправлены замечания: replay проверяет реальный
on-disk SHA импортированного MTF-модуля, а не только две переданные метки; capture
отклоняет строковые TF-ключи без изменения семантики; report явно помечает
исходный ZIP/HEAD как intended baseline (сам report ZIP/GitHub не проверяет)
и сохраняет наблюдаемые hashes зависимостей/fixtures. Два новых regression tests,
итого25 OK. Исходный ZIP отдельно проверен prepare_worktree на этом запуске.
