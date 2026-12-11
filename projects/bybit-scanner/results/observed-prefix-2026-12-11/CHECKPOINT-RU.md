# OBSERVED_PREFIX — рабочий checkpoint

Вход f47f2e520d4a6d6164977fee647891dac9d8c940, ветка tasklet/event-semantics-latency-2026-12-11.
Добавлены delivery-only gate, durable eligibility/attempt rows, source identity и CAS pending→sending, повтор gate после enrichment/подготовки текста, bounded 429 delay. Детектор, frozen S/T, формулы и UNIQUE(symbol,setup_id) не менялись. Unknown не повторяется.

Первый focused прогон: `python run_offline_tests.py test_stale_delivery.py` — 32 OK, из них 19 были повторно обнаруженными импортированными manual tests, 13 новых. Убрано повторное discovery; финальный прогон ещё впереди. Полный initial suite остановился на missing aiohttp; dependency установлена, это не product failure. Не считать full green.

Оригинальный ZIP: Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip, проверен SHA256 cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca. Извлечены только source/test assets, не settings/data. Scanner/server/live не запускались; все transports mock, non-loopback network заблокирована Python runner.

Не завершено: полный suite, независимый review, canonical observation.patch rebuild/equality, дополнительные retry/restart/DB-failure cases и итоговый отчёт. До завершения не deploy. OBSERVED_PREFIX сохраняет неизвестность открытого хвоста и gate→delivery интервала; не гарантия цены/исполнения.
