# Контракт и offline-проверка — восстановленная спецификация

Этот документ составлен по явному разрешению текущего запроса и фактическому коду; это не восстановление отсутствовавшего старого документа дословно.

- `manual_candidate`: сетап для ручной проверки, entry не проверялся.
- `baseline_code_entry`: сработала текущая экспериментальная формализация. Entry — прошлый close 15с, не executable price/fill/авторская сделка.
- `assessments.p3`, `assessments.mtf_liquidity`: экспериментальные оценки, отдельно от event_type и notification.
- `notification`: нормализованный статус, legacy wire delivery, фактическое API acceptance, lifecycle_status и unknown для доставки/прочтения/исполнения. Durable ACK имеет приоритет только в projection, исходная recovery/retry policy не меняется.
- Новые события: frozen inputs/hash, rules/hash/version, code hash, UTC/anchor, evidence линии/точек/закрытого пересечения. Degree и author verification неизвестны. Legacy evidence/version/times не реконструируются.
- Времена: close/обнаружение, latest market observation отдельно от неизвестной причинной exchange/received метки, enrichment start/end, enqueue, send attempt, invocation/response/ACK Telegram. Внутрипроцессные duration — monotonic; wall time — corrected estimate или local unsynced estimate. Invocation не доказанное socket write.
- `/api/export`: совместимый список baseline; `/api/events-export`: оба потока; `/api/latency-export`: журнал, counts/percentiles; `/api/evidence-export`: frozen input prefixes. UI использует тот же notification projection.

## Acceptance checks

New+legacy; отсутствие реконструкции/мутации истории; restart sending→unknown; crash после durable ACK; errors/429/retry; configuration failure без мнимого API request; cancellation; frozen input hash; terminal states; reused row IDs; API/export projection и loopback HTTP routes; отрицательные wall-deltas отдельно. Все тесты synthetic/offline, non-loopback TCP connect/DNS блокируются runner.

Differential: текущий engine против отдельно распакованного неизменённого ZIP; сравнение исходных signal полей и причин отказа с исключением только добавленной trigger_evidence. Prefix/parameter/random fixtures — не историческая доходность и не live replay. Отдельный static diff review production paths проверяет отсутствие изменений торговых и queue правил, но не доказывает неизменный live timing: hashing/SQLite добавляют overhead.

## Reproduce

1. Получить исходный ZIP через GitHub connection, сверить SHA256 из PROJECT-CONTEXT.
2. `python projects/bybit-scanner/prepare_worktree.py --source SOURCE.zip --destination NEW_EMPTY_PATH`.
3. В подготовленной внутренней папке создать Python 3.13 venv, установить requirements (проверено aiohttp 3.14.5).
4. `python run_offline_tests.py` — scanner не стартует; разрешён только loopback тестовых HTTP fixtures.
5. Отдельно распаковать original ZIP; `python verify_invariance.py /absolute/original/engine.py`.

Raw baseline fixtures зависят от uptime: last_sync=0 не всегда старше порога в свежем sandbox. Для воспроизведения baseline без изменения production можно обернуть runner: `import time,runpy; m=time.monotonic; time.monotonic=lambda:m()+1000; runpy.run_path('run_offline_tests.py',run_name='__main__')`. Offset только test-runner; patched tests используют monotonic()-1000. Overlay прогон прошёл без offset.
