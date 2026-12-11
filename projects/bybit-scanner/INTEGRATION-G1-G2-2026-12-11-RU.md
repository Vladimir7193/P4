# G1/G2 — начальный checkpoint интеграции

2026-12-11, исходный HEAD `b4918b711def55ca0f44c8ce7773d1e73011daed`.
Пользователь подтвердил узкий этап интеграции полного MTF snapshot и отдельных опор 1м/7м. Это observational change, не ужесточение фильтров и не доказанное улучшение доходности.

## База и прочитанное

База: `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`; ZIP+`implementation/` overlay, НЕ корневой исторический server.py. Прочитаны PROJECT-CONTEXT, CONTINUATION-G1-G2, G1-G2-DIAGNOSTICS, FINAL-VALIDATION, exact-call prototype и точки integration server.py. 25 method tests и 457 full — результаты прежних отчётов, пока не повторены этой итерацией.

## Следующие шаги

1. Добавить immutable assessment input snapshot точных native/recent аргументов, metadata source/duration/acquisition, code/schema/hash; атомарно сохранять outcome/result со snapshot.
2. Различить setup last complete close и MTF reference candle (для 7м reference остаётся last closed 1м). Legacy unknown оставлять null.
3. API/evidence-export/UI согласовать с новыми полями; отдельно formula unavailable и operational failure. Не выдавать пустые inputs за replay timeout.
4. Offline replay/parity/legacy/restart/deletion tests; synthetic SQLite overhead estimate/benchmark с честными ограничениями; migration/backup/rollback documentation.
5. Сохранять промежуточные checkpoints заранее, не ждать исчерпания бюджета. Общий пользовательский лимит задачи 380 credits; следующий review до крупных расширений scope.

## Не разрешено и не заявлено

Не менять reference цену, формулы, filters, eligibility, queue order/TTL/retry. Не добавлять product fetch. Не трогать main, live, settings/data, deployment/merge/PR. Не запускать server/START/BAT или реальные Bybit/Telegram/proxy. Секреты не нужны и не сохраняются. Не использовать текущие 100 candidates для tuning/holdout. Exact rules/precision/recall/profit/live latency не доказаны. На этом checkpoint code ещё не изменён, новые tests ещё не выполнены.
