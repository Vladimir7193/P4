# Независимая read-only проверка diagnostics

11.12.2026. Reviewer прочитал runner/results/log и target paths server/engine; тесты самостоятельно не перезапускал. Существенных invalidity harness не обнаружено. Это дополнительная проверка, не независимый test run и не production sign-off.

- AST extraction сохраняет все пять методов, включая staticmethod.
- Actual entry_15s и evaluate INSERT OR IGNORE участвуют в проверке.
- Контроль N записывает один baseline; queued supersession и in-flight discard дают ноль записей; узкий existential claim подтверждается outputs.
- Barrier задерживает возврат готового расчёта, а не моделирует CPU duration. Это допустимое расписание обновления до acceptance, не benchmark.
- После обновления latest close age=3с, old N age=18с: результат не объясняется stale time guard.
- In-flight positive вычислен: корректно говорить «не сохранён qualifying prefix», а не «никогда не обнаружен/не рассчитан».
- Synthetic fixed setup не устанавливает существование/стабильность production setup, live incidence, loss, latency или безопасность принятия stale result.
- Harness SQLite schema не проверяет весь production schema/migration; minute-only recovery/rules-change — controls, последняя rejection намеренная.

Источник: review worker `a_8hzjh5vprhqfmvspgbs0`, ответ 2026-12-11 19:25:08 UTC в coordinating investigation thread `a_59605gqycgb2ws015xpz`.
