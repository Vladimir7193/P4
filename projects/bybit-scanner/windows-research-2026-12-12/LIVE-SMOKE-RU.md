# Ограниченный public smoke — НЕ ПРОЙДЕН

12.12.2026, код73a36b6f7fa2b50b63c5988e6cfda6e207601326. Цель: короткая direct/no-proxy проверка публичного транспорта, не сигналов/доходности и не часового прогрева. Запуск `python run_live.py --symbol BTCUSDT --seconds 12` под внешним ограничением80s. `P4_PROXY_HTTP` явно исключён; proxy пользователя не читался/не использовался. Trading/notifier не запускались.

Фактически07:26:08.989–07:26:12.058UTC: exit1, initial `/v5/market/time` не прошёл3 попытки. Runner сохранил `clean_end=false`, failure_type=RuntimeError,3 `rest_failure`. Отдельная read-only диагностика того же fixed public endpoint подтвердила **HTTP403**; содержимое страницы/заголовки не логировались. Причина403 не установлена: региональную или иную политику не угадываем. Никаких обходов/дальнейших сетевых попыток не было.

WS, subscribe ACK, REST minute history и live detector **не достигнуты**, market signals=не измерялись. Это НЕ successful live smoke и НЕ доказательство дефекта ACK patch. Нужен разрешённый работоспособный маршрут/хост, затем повторить smoke и сохранить clock/ACK/bootstrap/reset/clean-end. Windows runtime/endurance остаются непроверенными.

Evidence в `evidence/review-2026-12-12/smoke/`: исходные stdout, run.json, audit.jsonl, input ledger+manifest и безопасная HTTP-status диагностика. State DB/settings не публиковались. Source hashes в run.json идентифицируют код; это не рыночная выборка. Торговых операций и уведомлений не было.

## Дополнение: ограниченная попытка через предоставленный proxy

После direct403 по согласованию выполнены runtime-only proxy попытки, без публикации credential, без изменения кода runner. Первая автоматическая попытка распознавания формата не запустила сеть. Предварительный proxy запуск07:28:01UTC и повтор с декодированным исходным сообщением07:28:21UTC оба завершились exit1 на initial time REST (3 failures, clean_end=false); WS не достигнут. Предварительную интерпретацию proxy нельзя считать верифицированной конфигурацией. Уточнённый запуск также не подтверждает, что предоставленный маршрут работоспособен из этого окружения: runner намеренно не пишет exception text, поэтому конкретный HTTP/connection/auth исход не установлен. Утверждать, что proxy в целом не работает, нельзя. Новых попыток не делать без диагностики на стабильном хосте.

Sanitized evidence двух запусков сохранены в подпапках proxy-preliminary и proxy-verified-parser; в git нет runtime proxy/секретного исходного сообщения/env/state DB/settings. Ни одна попытка не дала usable market recording, signals/quality не измерены. Следующее действие — проверка корректного формата/разрешённого маршрута на стабильном хосте, затем smoke до ACK+history; не повторение неограниченных сетевых попыток.
