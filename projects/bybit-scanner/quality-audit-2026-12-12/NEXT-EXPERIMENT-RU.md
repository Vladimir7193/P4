# Следующий шаг: preregistered ticket-aware paired replay conformance

Статус: **план, не выполнен**. Не меняет стратегию, не добавляет RSI/retest/RR thresholds, не заявляет fidelity Андрееву. Нужны реальные записанные данные; такого входа в текущем аудите нет.

## Вопрос и границы

Можно ли на одном availability ledger воспроизводимо сопоставить исходный Scanner и candidate, различая изменение temporal eligibility, unknown и queue effects, не выдавая их за рыночные false positives/misses?

Минимальный run: заранее зафиксированные один liquid symbol, UTC начало/конец 30-минутного evaluation window и отдельный warmup достаточный для всех зависимостей стратегии (граница и объём фиксируются до replay; warmup не входит в denominator). Не выбирать окно по результатам сигналов. Наличие достаточной minute истории не превращает неизвестные archived15s в доступные данные. Code hashes, settings без секретов, universe и metadata фиксируются до исполнения. Не добавлять фильтры и не настраивать thresholds по этому окну. Baseline: original ZIP SHA256cc5ea2…; candidate: ZIP SHA256aba4bf… из отчёта.

## Вход: immutable ledger + manifest

Manifest: schema_version, recording_id, SHA256 всех файлов, source/build hashes, symbol universe, rules/settings (без токенов/прокси), UTC boundaries, warmup boundaries, session clock-domain mapping, recorder version и drop counters. Поля неизвестной доступности остаются null с reason, не close+grace.

JSONL event минимум:
```json
{"seq":1,"session_id":"s1","kind":"trade|minute_confirm|rest_reply|stream_reset|clock_sample|rules_change|universe_change|materialization","symbol":"X","exchange_ms":0,"receive_wall_ms":0,"receive_mono_ns":0,"usable_mono_ns":null,"revision_id":"hash","caused_by_seq":null,"payload":{},"unknown_reason":null}
```
`kind` в примере обозначает enum вариантов, не буквальное значение с pipes. Raw trades/confirmations, response payloads, corrections и reset должны сохраняться так, чтобы тот же ingestion/finalizer мог восстановить локальное knowledge state. materialization записывает фактическую доступность revision, не исторически придуманную. Clock domains после restart не сравниваются без mapping; неизвестное становится censored. Чувствительные HTTP headers/credentials не писать.

## Дизайн

1. Два arm запускаются offline в отдельных процессах, без real requests/notifier/orders, получают одни seq и виртуальные clocks. Не сортировать по exchange timestamp вместо receive order. Проверить одинаковый input SHA. Любой неподдерживаемый baseline setting — явный incompatibility, не молчаливое изменение.
2. Native pipeline profile каждого arm сохраняет его реальные temporal/queue gates; намеренное различие horizons не устраняется. Для анализа при одинаковом knowledge snapshot фиксируются T, D и полный список доступных revisions; semantic deltas выводятся отдельно от queue effects.
3. Независимый expected ledger регистрирует каждый15s close **до** admission, из manifest окна/continuity recording, а не из telemetry evaluated/saved-only rows. Missing feed/recording spans — unknown/censored, не отрицательный label.
4. В отдельном diagnostic reference profile каждый known complete prefix вычисляется без потерь очереди с теми же правилами данного arm. Это benchmark denominator code-reference, не новая production policy и не авторская разметка. Native pipeline vs reference объясняет scheduler misses; original vs candidate объясняет semantic differences. Повторы одного setup/entry дедуплицируются по заранее объявленному правилу отдельно от close-level coverage.
5. Сначала deterministic service schedule (фиксированные test durations), затем отдельный native timed profile при необходимости. Simulation latency не публикуется как live latency. Harness overhead/virtual clock и actual CPU timing отмечаются раздельно. Не делать latency SLA из30минут одного символа.

## Выход: append-only linkage и сводка

Одна outcome row на expected close и arm, плюс отдельные attempt/event rows:
```json
{"arm":"baseline|candidate","prefix_id":"recording/session/symbol/close","trigger_close_ms":0,"decision_mono_ns":0,"input_revision_hash":"hash","ticket_id":"id-or-null","attempt_id":"id-or-null","replaces_ticket_id":null,"state":"known_negative|positive|unknown|censored|superseded|overload_rejected|stale_rejected|error","reason":"explicit","setup_id":null,"signal_id":null,"started_mono_ns":null,"completed_mono_ns":null,"persisted_mono_ns":null,"temporal_eligibility":null}
```
Ticket request identity и stable prefix/revision identity — разные поля. Same-input repeated schedule не создаёт новый unique close. Superseded old ticket имеет собственный outcome и явный successor. Старый ticket не присваивается новому cache prefix. Несколько attempts допустимы; каждый имеет parent ticket. reason сохраняет конкретный guard/unknown.

Сводка: unique expected known/unknown/censored closes; attempted/computed per unique prefix; code-reference positives и native persisted matches/misses с причинами; deduped emitted entries; superseded requests отдельно от уникальных opportunities; admission/overload/errors/restarts/drops; eligibility/entry/SL/RR deltas; latency p50/p95/p99 с N и выбранными endpoints, включая censored/неокончившиеся attempts. Не складывать cross-cutting unknown+queue+duplicate как непересекающиеся категории без явно заданной partition.

## Acceptance gates (pass/fail до рыночных выводов)

- **G1 Input integrity:** input/build/config hashes совпадают с preregistration; seq gaps, recording drops и restart domains учтены. Неизвестные сегменты не имитируют known market. Недостаточная запись → experiment invalid, не нулевые misses.
- **G2 Identity conservation:** на каждый expected prefix есть terminal known outcome либо explicit unknown/censored; attempts ссылаются на правильный ticket+prefix, orphan/unmatched=0. Одно admission replacement не становится invented unique loss. Fixture unchanged reschedule и old-ticket/new-cache из audit probe правильно атрибутируются.
- **G3 Determinism:** два повтора каждого arm на deterministic schedule дают одинаковые semantic outcome hashes и counts (игнорируя оговорённые wall/CPU timing поля); future append не меняет frozen historical outcomes. Corrections/reset обрабатываются согласно recorded availability, не переписывают прошлое.
- **G4 Safety/noninterference:** network/order/notifier attempts=0; instrumentation не меняет detector inputs/outputs в контрольном synthetic conformance; unknown не upgraded по поздней информации. Никакого исправления стратегии ради pass.
- **G5 Honest report:** отдельно представлены eligible/unknown/queue/discard stages, native vs reference, differences T/D horizons, sample N и coverage. Market precision/recall и profitability остаются N/A без labels/fill assumptions. Провал любого gate блокирует quality-improvement conclusion, а не скрывается из denominator.

## После conformance, не в этом минимальном run

Независимые blinded labels setup/anchor/entry с зафиксированными правилами и adjudication, не скопированные из сигналов arm; отдельно подтверждать источник правил Андреева. На labelled eligible universe precision=TP/(TP+FP), recall=TP/(TP+FN), unknown/censored и matched opportunities публикуются рядом, с uncertainty и без post-hoc отбора. Для precision/recall нужны и неуведомлённые участки, а не только выборка emitted signals.

Chronological development/validation/untouched holdout, единый fill convention после decision/notification, bid/ask spread, fees, slippage, funding и ambiguous intrabar stop/target. NetR без исполнимых quotes/fill assumptions не считать фактом. Если затем проверяется фильтр — baseline против **одного** изменения за раз. Такое расширение требует отдельного решения после прохождения gates, не входит в текущий аудит.
