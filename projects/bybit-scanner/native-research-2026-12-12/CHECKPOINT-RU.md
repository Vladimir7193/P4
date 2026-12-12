# Native research — checkpoint 12.12.2026

Исходный HEAD: `34d482cfb47f95f14cbeebe9aa9bff67d9f6267d`. Прочитаны public-capture HANDOFF/REPORT/OPERATIONS и ticket-aware NEXT-EXPERIMENT. Старую smoke запись не повторяем: gaps и native N=0 не позволяют ответить на вопрос о текущем R/R.

Ближайший небольшой этап: отдельный offline-safe adapter над candidate Scanner, без изменения production server/defaults. Использует native finalizer, admission queue и evaluate_async, но НЕ Scanner.start(), maintenance, HTTP server, notifier, manual MTF scanner. Network/trading/notification paths запрещены. Сравнение baseline delivery gate и executable RR — shadow-only, не переключатель торговой стратегии.

Прогрев core research profile: полные bounded tails 4500 последовательных минут и 240 последовательных 15с свечей после reset, фактическая materialization provenance; это более консервативно, чем native минимум. Дополнительные notification MTF enrichment не запускаются, их latency null. 4500 минут — предел cache текущего core, не универсальное правило трейдера.

Будет проверяться на синтетических положительных controls реальным detector без подмены setup/entry. Рыночная запись с достаточным прогревом и native paired experiment ещё НЕ выполнены. Для неё необходим отдельный устойчивый хост и проверенный recorder→adapter bridge, не запускать старый incomplete ledger как full continuity. Ни P3 strict, ни opposing-liquidity, ни retest не добавлять.
