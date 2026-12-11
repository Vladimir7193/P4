# Observational accounting — промежуточный checkpoint

Пользователь выбрал «Добавь учёт без изменения сигналов», 11.12.2026. Реализация в работе; это НЕ готовый/проверенный выпуск.

Добавлен изолированный bounded process-local scan_observation.py, best-effort hooks в scanner и дополнительное поле scan_accounting существующего latency export. Нет новой DB schema, сетевых вызовов, фильтров, TTL/ordering/дедуп/политики отправки. Накопление обнуляется при restart; coverage universe только наблюдаемые закрытые prefixes при schedule/start, начиная с первого latest в каждом scope. Это не all-exchange completeness/replay.

Следом: focused scheduler/accounting/unchanged-behavior tests, fault isolation и ограничения overhead. Age/stop/target информация только диагностическая по retained closed OHLC, никогда отказ/исполнение. На этом checkpoint тесты ещё не завершены, production не запускать. Main/live/deploy запрещены.
