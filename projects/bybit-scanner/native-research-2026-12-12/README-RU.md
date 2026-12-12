# Isolated native core adapter — 12.12.2026

## Что реально работает

Отдельный `ResearchScanner`, не production patch. На **синтетических** complete-market controls реально проходят native `trade → finalizer → put → admission → scan_worker → evaluate_async → calculate_snapshot → evaluate → SQLite signal`, затем shadow baseline gate + executable R/R. Setup/entry detector НЕ подменены. Второй control создаёт текущую quote внутри frozen SL/TP, при которой baseline helper ещё eligible, но executable R/R ниже1.5. Это достижимое различие правил, **не реальный рыночный false positive**, не оценка частоты/доходности. Записаны два положительных synthetic audit; actual market native positives и paired original/candidate = **0**.

Производственные server/engine/defaults/ZIP/main не менялись. `telegram_enabled=False`, manual candidates выключены, P3 strict=False. P3/opposing liquidity/retest не добавлены. Семантика правил Андреева не утверждается.

## Запуск из checkout этой ветки

```sh
# Не запускать server.py, Scanner.start() или установочные bat.
# Зависимость тестов: aiohttp; фактически использована 3.14.5, Python3.15.1.
# В отдельном окружении: python -m pip install aiohttp==3.14.5
unzip -q projects/bybit-scanner/session-2026-12-12-resume/Bybit-Scanner-A-QUEUE-CANDIDATE-2026-12-12.zip -d /tmp/p4-native
cd projects/bybit-scanner/native-research-2026-12-12
export PYTHONPATH=/tmp/p4-native/Bybit-Scanner-A-QUEUE-CANDIDATE
python -m unittest -v test_research
python run_synthetic_control.py --output /tmp/p4-positive-new
# output должен НЕ существовать; созданные материалы не являются live recording.
```

В tests и positive runner используется fail-fast socket guard для native execution, плюс запрет get/telegram/notifier/enrichment/start в subclass; ClientSession/HTTP server/maintenance/transport streams не стартуют. Это защитная мера Python, не OS sandbox. Использовать также OS egress deny для offline workers на стабильном хосте. В родительском Scanner торговых вызовов не найдено; adapter не добавляет exchange order API. Установка aiohttp — единственный выполненный здесь внешний dependency download, не рыночная запись.

## Прогрев и доступность

Источники bounded research profile: `server.Scanner.put`: minute cache4500, fine cache1200; `engine.entry_15s`: использует последние240fine. `setup_7m` минимум `max(60,cci_period+12)` агрегированных7м баров, но pivots/zone/setup ищутся по доступной minute истории. Поэтому adapter **консервативно** требует весь4500minute tail и240fine (1ч) после stream boundary, а не выдаёт60×7 минут за доказанный достаточный lookback. 4500минут=75ч, это cache-bound code profile, НЕ минимальное требование стратегии/автора. Дополнительные notification MTF dependencies не покрываются.

Вход должен сначала пройти native `put`/`trade`, revision availability появляется в текущем процессе. Native selector исключает candle close>T и unknown revisions. Warmup проверяет contiguous/minute freshness относительно T, валидность OHLCV, fine tail/gap/boundary; native guards дополнительно проверяют synchronized и freshness decision now. `put` сортирует/дедуплицирует timestamp; corrections меняют revision. Нельзя объявлять arbitrary archived15с фактически доступными live inputs: такой replay остаётся conformance materialization в новом процессе.

Обнаруженный edge: bulk `put(15, >1200)` может выдавить minute provenance из общего5700revision index, поскольку native put наблюдает и уже не retained batch rows. Controls подают только retained1200fine; **server не исправляли**. При таком unknown нельзя обходить gate или дорисовывать timestamps. Collector bridge должен подавать bounded chronological batches и проверять целостность индекса.

## Что НЕ реализовано / не измерено

Это isolated **candidate-native core** adapter, НЕ полный live pipeline и НЕ original-vs-candidate paired replay. Нет live recorder→adapter bridge, native WS subscribe/dedup/ACK replay, REST/warm orchestration, надёжного supervisor, independent expected-close denominator, G1–G5 conformance по реальному рынку. История в controls синтетическая. Virtual `now` и usability в новом execution не равны historical availability.

Native notifier не запускается; MTF enrichment не вызывается; baseline_delivery_gate вызывается синхронно отдельно. Его `baseline_eligible` — статус safety helper **без telegram enable/полного notifier/enrichment gates**, не разрешение на реальную отправку. Production send latency, MTF latency и транспортные попытки — null. Никаких уведомлений/торговли не было. Не исправляет production R/R и ничего не отфильтровывает в стратегии.

Audit append+flush+fsync измеряет local admission→worker→detector→shadow endpoints с ticket identity и отдельным stable input-prefix hash. Durations содержат instrumentation/fsync/thread overhead; не CPU time, не market SLA. Replaced tickets получают explicit superseded terminal; pending/inflight на shutdown censor. `no_new_persisted_signal` — НЕ known-negative detector label (может быть duplicate/guard/discard); не использовать его как recall denominator. Полной conservation ledger всех ожидаемых closes ещё нет.

Quotes — локальные validated snapshots, TTL2000ms assumption, cleared при reset. Generation/finite/crossed/future/stale guards. Не моделируются size/depth/fill/impact/funding. Fees0/5bps per side, adverse slip0/2bps per leg — assumptions. Economics formula без изменения скопирована из предыдущего `public-capture-2026-12-12/replay_public.py` на34d482c.

## Точное продолжение на стабильном хосте

1. Выделить отдельный foreground/systemd-supervised процесс с persistent disk, монотонными часами и start/end clock samples; настроить process exit/error/heartbeat monitoring. Tasklet background process для часовой записи не считать гарантированным. Секрет proxy только runtime environment/secret store, не args/config/log/репозиторий.
2. Реализовать и отдельно протестировать public-only recorder bridge: реально полученные closed minute history4500 (например5 страниц public REST, исключить open/future), WS trade/kline-confirm/BBO + ACK, dedup, raw/normalized provenance, gaps/resets и materialization events. Не открывать auth/order/notifier endpoints. Перед live запуском снова проверить whitelist внешних вызовов.
3. До записи зафиксировать symbol, UTC bounds, **не менее1ч непрерывных15с после полной подписки/reset**, затем отдельное fixed evaluation window (предыдущий план30минут), builds/config/cost assumptions/universe. Reset/gap обнуляет fine warmup, не продлевает evaluation по результатам. На quote-only smoke не тратить новый цикл.
4. Добавить bridge→native integration controls, original/candidate isolation и independent expected-close universe; G1–G5, unknown/censored counts, reproducibility, no-lookahead. Если период неполон — invalid experiment, не ноль сигналов.
5. На actual frozen positives считать current baseline gate vs RR после всех настоящих awaits/enrichment (сейчас их нет), сохранять fresh same-input BBO и terminal linkage; отдельно сравнивать original/candidate. Только после этого оценивать частоту R/R deterioration. Без независимых labels/holdout нет precision/recall/profit claims. Следующий фильтр — один отдельный эксперимент; не смешивать P3/liquidity/retest.
