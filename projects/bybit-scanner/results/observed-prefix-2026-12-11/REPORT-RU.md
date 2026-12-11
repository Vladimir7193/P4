# OBSERVED_PREFIX — реализация и offline validation, 11.12.2026

## Проверенная база и границы

Ветка `tasklet/event-semantics-latency-2026-12-11`; input `f47f2e520d4a6d6164977fee647891dac9d8c940`. Первый кодовый checkpoint `1ed3257596e81c3a09589c18f34bee0b7aaeb5e6`. Финальный проверенный кодовый SHA **795e9767f311a5ae885442c61347bffbc69d0cab**. Последующий docs-only commit не меняет проверенный runtime code. Сбросов ветки не было.

Режим OBSERVED_PREFIX ранее согласован Владимиром; повторное согласование режима не требовалось. Реализован delivery-only gate для baseline_code_entry. Detector/engine, E/S/T формулы, P3/MTF логика, manual candidates и UNIQUE(symbol,setup_id) не менялись. Нет торговли, старта scanner/server, Bybit/Telegram/proxy/live/deploy/main/PR/merge.

## Изменения

- `implementation/stale_delivery.py`: чистая проверка frozen E/S/T/t0, LONG/SHORT inclusive stop/target, исключение trigger OHLC до close, оба уровня → BOTH_TOUCHED_ORDER_UNKNOWN без порядка/PNL. Полнота закрытого prefix от trigger-close, duplicate/gap/invalid OHLC → HELD_UNKNOWN; positive post-trigger partial OHLC veto при проверяемой временной принадлежности. Tail всегда unknown; отсутствие partial не доказательство свежести.
- `server.py`: source event_uid/run/boundary при freeze; отдельные durable delivery_safety/delivery_attempts; terminal veto сохраняется и не исчезает после возврата цены. Legacy без source → hold/TTL; другой process/run/boundary → source invalid, а не восстановленная история. Gate до enrichment и повторно после подготовки текста; ready/history/candle/clock/minute/15s/current-symbol guards. Pending FIFO hold paced 1с. Claim pending→sending условный, с attempt_id и snapshot в одной SQLite transaction.
- Retry TTL от исходного t0, после 429 новый gate, новый attempt_id/тот же event_uid. Валидный retry_after не сокращается; malformed/negative получает безопасную задержку. Unknown не auto retry; sending при restart остается unknown. Optional scan/send diagnostics не владеет eligibility и не маскирует transport result. ACK сохраняется как sent даже при invalidation во время запроса (sent_revoked + attempt outcome sent).
- `event_contract.py`: новый safety module включен в implementation hash. API projection сигналов содержит eligibility отдельно от transport.
- `test_reliability_delivery.py`: только fixture prerequisites. Старые прямые INSERT теперь получают freeze provenance; виртуальный feed продвигает реальные synthetic closed candles вместе с pacing clock. Production guards не ослаблены.

## Воспроизведение и результаты

Оригинал: `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Ошибочно сначала выбран MANUAL archive; hash assertion остановил подготовку, он не использовался для результатов. Из правильного ZIP извлечены только source/test/selected research assets, никогда settings/data/private presets. Python3.15; aiohttp3.14.5/yarl1.25.1 установлены для test runtime.

В изолированном code-only каталоге с implementation overlay:

```sh
python run_offline_tests.py test_stale_delivery.py
python run_offline_tests.py
```

**19 новых focused tests OK (0.224с), полный suite 501 tests OK (13.112с).** Python runner блокирует non-loopback connect/DNS, не OS-level sandbox; Telegram mock. Логи targeted.log/full-suite.log. Первый full run до установки aiohttp имел17 import errors; следующий495 run имел3 legacy fixture failures (отсутствие нового source/freshness evidence), исправлено указанным test-only изменением. Initial focused log содержит13 новых +19 повторно discovered импортированных manual tests; повторное discovery устранено. Не выдавать initial32 за32 новых.

Покрыты LONG/SHORT equality stop/target/both, trigger excursion, gaps/truncation/duplicates/NaN, partial hit/time unknown, original TTL89999/90000/90001, future trigger, final enrichment recheck, terminal price-return, 429→touch/TTL и clean retry same UID/new attempt, unknown no retry, restart sending, optional diagnostics failure, source change/dedup, DB claim fault zero HTTP, invalidation during HTTP keeps ACK.

`observation.patch` пересобран против оригинала. `patch --batch --fuzz=0 -p1 -i observation.patch` → exit0. Все78 выбранных assets patched tree равны original+canonical overlay по именам/SHA256; manifest.json и patch-apply.log. Patch SHA256 `61ad653ad982b18da3f9bad570a5ed6fa5d7afc40be0ac280da715762f51bdcf`. Это content equality, не deployment verification. Engine bytes unchanged.

## Честные ограничения / unfinished

Это не гарантия актуального/исполнимого entry, доставки человеку, доходности или отсутствия касаний в неизвестном открытом хвосте. Синхронный локальный final snapshot→coroutine invocation НЕ доказывает свежесть на момент network write/Telegram ACK: transport может ждать сеть, рынок меняется. Текст сообщения обозначает OBSERVED_PREFIX и неизвестный хвост.

Не исчерпаны все варианты crash windows, global SQLite failure после фактического ACK, durable ACK reconstruction, два реально параллельных notifier/разные процессы, telemetry eviction saturation, exchange late/correction permutations и timestamp/freshness boundaries. Есть CAS и текущие restart/source guards, но не утверждение полного formal proof. Во время HTTP source invalidation сохраняется существующим механизмом; market breach после invocation классифицируется по доступному snapshot при завершении, не полным intrarequest tick journal. 429 backoff применяется существующим sleep в текущем процессе; после restart старый pending source не переиспользуется (run mismatch veto), отдельного durable retry scheduler нет.

Следующий шаг: отдельное решение о bounded независимой расширенной offline fault/race проверке и, при необходимости, улучшении durable transport audit. Телеметрия optimization отдельно. Не запускать benchmark/market/live/deploy автоматически.

## Бюджет

Новый лимит380 total,60 reserve. Последняя проверка21:04:11Z:304 recorded (worker217/main87); после нее только документация и GitHub save. Это не окончательный счет; exact final billing проверяется отдельно. Остановка до новых расширений, все материалы сохраняются в той же ветке.
