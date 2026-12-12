# Независимая остаточная матрица T13–T20

Basis: code `135d85084ebb8bf0fc608c843e22f22a0bad109a`, docs `8429fe0e0668ebb1186bb0d5dadfae2e4724db9a`; independent evidence commit `871cbb21fff3965c8af572c6b3a2a7707fcf6af8`. G1 PASS; G2 PARTIAL / STOP; G3 NOT RUN. PASS ниже ограничен synthetic contract, не означает весь research gate.

| ID (исходный protocol) | Независимый результат | Остаточный пробел / решение |
|---|---|---|
| T13 schema/journal | /2 roundtrip/seq/integrity; write faults/correction; v1 fail-closed; собственный durable roundtrip PASS | F1: H0 invalid_plan entry* absent вместо contract null. Нельзя strict-all-contract GO. Local filesystem, не distributed/live durability. |
| T14 identity/run/restart/secrets | setup/run separation, idempotence/restart, config/version/canary whitelist suites повторены; собственный restart PASS | Изменение F1 payload поменяет eventId; compatibility/version policy решить до кода. /1 migration не разрешена. Нет live exactly-once certificate. |
| T15 signal→attempt→fill | T1/H1/H0 separate signal/attempt source, open hash+time, changed open ID, future HLC noninterference, missing/gap/invalid/adverse outside-plan PASS | F1 signal-time rejection shape не uniform; причина/source/no-fill корректны. Invalid HLC direct boundary отдельно от строгого comparator admission. Synthetic only. |
| T16 frozen plan/costs | 213 execution assertions и собственный adverse-fill boundary PASS; freezePlan/cost arithmetic не менялись | Calibration реальных spread/slippage/fees не выполнялась. F1 не доказывает PnL дефект. |
| T17 stop/target/ambiguity | Entry/later bar stop/target/both/stop-first/gap suites повторены; собственный outcome mutation без смены fill PASS | Intrabar order неизвестен. Не intrabar reconstruction и не exact MAE/MFE. |
| T18 horizon/missing | 79/80/81, gap unknown, censor suites PASS; invalid future HLC fill→unknown entry retained direct probe PASS | Нет receive timestamps/live latency; invalid closed data comparator не допускает. |
| T19 H0/T1/H1 native/policy | Авторские 9 lifecycle/181 checks повторены; собственная геометрия 24/40/64: 4 случая×105 prefixes; no-B H0/H1 signal87, общий execution и provenance PASS | PARTIAL в полном gate: не полный native pre-horizontal rejection ledger. Mixed LONG/SHORT native counters не LONG eligible denominator. H0/T1 — разные целые lifecycle политики; H1 не требует B. Нужен явный finite-synthetic acceptance boundary или отдельное разрешение instrumentation, не переименование counters. |
| T20 reproducibility/metrics | Published bytes/hashes связаны; rerun G1/G2; deterministic event identities, accounting/paired/unmatched/delay/missing, CLI artifact certificate/fault/split-leak refusal suites PASS | PARTIAL: dependency-aware uncertainty estimator/estimand/block duration/boundary/min-block/seed policy не согласована; MAE/MFE OHLC proxy/bounds convention не согласована/не реализована. Frozen market universe/availability/dataset/config/cost/split/purge/untouched holdout отсутствует, market/holdout run не выполнен. Fixture codeCommit всё ещё declared only; external byte association не меняет runtime декларацию. |

## Что нужно согласовать, а не делать автоматически

1. F1: uniform null payload + identity/version regression либо явное optional-field исключение. Runtime fix без нового OK запрещён.
2. T19: принять конечный synthetic scope с ограничением pre-horizontal rejection coverage либо отдельно разрешить расширенную instrumentation/новые ручные fixtures.
3. T20: отдельно выбрать и проверить excursion/uncertainty метод. Предыдущий T19-T20-METHOD-PLAN-RU.md — только предложение, не authorization. Не выбирать параметры по holdout.
4. Только после технического и методического решения — отдельный frozen G3 dataset protocol/разрешение. Никаких выводов о качестве до такого исследования; HTML/observation/strategy-source стадия согласуется отдельно.
