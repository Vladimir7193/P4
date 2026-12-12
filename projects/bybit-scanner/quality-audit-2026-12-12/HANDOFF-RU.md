# Checkpoint / продолжение bounded quality audit

12.12.2026. Source HEAD7682f7b21f45b5528e104a85891d98e9ef0aa94d, ветка tasklet/event-semantics-latency-2026-12-11; main и runtime не менялись. Этот checkpoint дополняет, не заменяет исходные `session-2026-12-12-resume/CHECKPOINT-RU.md` и `FINAL-MANIFEST.json`.

## Что читать

1. `REPORT-RU.md`: подтверждённые findings, pinned GitHub line refs, команды, scope/limitations.
2. `NEXT-EXPERIMENT-RU.md`: один минимальный replay conformance, input/output schemas и acceptance gates.
3. `evidence/`: два535-test logs (первый1failure, второйPASS),32-test isolated repeat, artifact/hash check, canonical invariance и controlled accounting probes.
4. `probe_accounting.py`: воспроизводит findings на распакованном current candidate, не модифицирует runtime.

## Подтверждённый итог

Candidate/original SHA совпали,67manifest hashes совпали. Invariance PASS1490entries/150positive,864setup,680prefix,2frozen. Первый full suite535 дал1maintenance failure; повтор32server/535full PASS. Clock-controlled probe: initial repair warm0при monotonic30, warm1при61. Поэтому535 deterministic guarantee не установлена.

Same-input repeated schedule считает superseded из-за нового D; это **не** доказанные потери уникальных входов. Old admitted ticket после нового cache безопасно rejected, но observation привязана к новому prefix; это **не** unsafe entry, а измерительная attribution error. Market precision/misses/latency/unknown-rate/queue-loss-rate/profit не измерены: real recording + независимых labels нет.

## Следующий минимальный шаг

Ticket-aware paired recorded-stream accounting conformance до любых quality conclusions, gates G1–G5 из плана. Сначала предоставить immutable recording либо отдельно согласовать read-only recorder. Без trading/notifier/proxy, без новых фильтров. Затем независимые labels/chronological holdout с costs, только отдельным этапом. Fidelity Андрееву не подтверждена и правила автора не пересказывались как факт.

В этом run не проверяли live WS/endurance/Windows migration/browser UI/notifier O1/O2 заново. Не объявлять candidate live-certified. Документы/пробы — аудит; стратегия не менялась.
