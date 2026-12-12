# Ограниченный public smoke — НЕ ПРОЙДЕН

12.12.2026, код73a36b6f7fa2b50b63c5988e6cfda6e207601326. Цель: короткая direct/no-proxy проверка публичного транспорта, не сигналов/доходности и не часового прогрева. Запуск `python run_live.py --symbol BTCUSDT --seconds 12` под внешним ограничением80s. `P4_PROXY_HTTP` явно исключён; proxy пользователя не читался/не использовался. Trading/notifier не запускались.

Фактически07:26:08.989–07:26:12.058UTC: exit1, initial `/v5/market/time` не прошёл3 попытки. Runner сохранил `clean_end=false`, failure_type=RuntimeError,3 `rest_failure`. Отдельная read-only диагностика того же fixed public endpoint подтвердила **HTTP403**; содержимое страницы/заголовки не логировались. Причина403 не установлена: региональную или иную политику не угадываем. Никаких обходов/дальнейших сетевых попыток не было.

WS, subscribe ACK, REST minute history и live detector **не достигнуты**, market signals=не измерялись. Это НЕ successful live smoke и НЕ доказательство дефекта ACK patch. Нужен разрешённый работоспособный маршрут/хост, затем повторить smoke и сохранить clock/ACK/bootstrap/reset/clean-end. Windows runtime/endurance остаются непроверенными.

Evidence в `evidence/review-2026-12-12/smoke/`: исходные stdout, run.json, audit.jsonl, input ledger+manifest и безопасная HTTP-status диагностика. State DB/settings не публиковались. Source hashes в run.json идентифицируют код; это не рыночная выборка. Торговых операций и уведомлений не было.
