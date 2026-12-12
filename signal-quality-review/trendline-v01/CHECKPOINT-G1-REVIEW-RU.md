# G1 — пакет проверки причинного ядра, 12.12.2026

Продолжение `f134724b0f8d96fd7e1b9f06659ebd70d2fe7fef` и исходной точки `9e481c30d048af05760c43e04de0ad432177bae5`. Актуальная точка входа — этот документ. **Все 7 offline suites проходят. G1 представлен на проверку; G2/G3 не начинать до проверки этого пакета.** Это технический синтетический результат, не прибыльность/торговая готовность.

## Поставка

Новые изолированные `incremental-replay.js`, `test-matrix.cjs`, `test-incremental.cjs`, `test-baseline-invariance.cjs`, `run-g1.cjs`, `fixtures/matrix-cases.json`; stdout и точные hashes — `G1-TEST-RESULTS.txt` и `G1-TEST-EVIDENCE.json`. Старые context-adapter/trendline-core/baseline-loader/fixtures и исходный HTML не менялись. Никаких UI/network/live/Entry/Telegram integrations.

Команда из корня:

```
node signal-quality-review/trendline-v01/run-g1.cjs
```

Node v26.12.1, **7/7 exit 0**. Runner записывает только тестовые evidence-файлы, не G2 research ledger. Он запускает context, trendline, parity, default, matrix, incremental, baseline-invariance. Каждая команда/полный stdout/exit code и SHA-256 каждого test/module/fixture содержатся в evidence.

## Карта T01–T12

| Проверка | Доказательство в offline scope |
|---|---|
| T01 | `test-context`: ATR exact native parity/warmup/gap, tie/dual, quality equality. `test-matrix`: inclusive swing/ret/span/impulse/efficiency + adjacent rejects, geometry p2=p0 и p2<p0, quality reject не leg_consumed, первый ret reject не потребляет ногу. `test-parity`: 48 seeded histories ×160 bars, наблюдение native raw/alternating/geometry/quality/p0-validity до horizontal gates. |
| T02 | `test-default`: 4/3 exact OHLC, p2=56 доступна только на close60, все prefixes. `test-context`/`test-incremental`: последний незакрытый OHLC не влияет. |
| T03 | `test-default`: B40/B48 → последняя B48. `test-matrix`: full OHLC B48=105 → missed без fallback, no B; equal-A исключается до выбора B; выше A меняет native p1, не используется как B старой A. Invalid unit anchors: equal/above/boundaries p1/p2. |
| T04 | `test-context`: rightmost ties, dual marks, gap reset/native parity; `test-matrix`: full dual B не пригодна, предыдущая пригодная B40 выбирается по определению; `test-parity`: непрерывность raw window. |
| T05 | `test-matrix`: первая p2=56; более низкая72 → leg_consumed, более высокая72 не заменяет native low; p2/B/ATR frozen; новая p0=72/p1=88/p2=100 — новый key. Full no_anchors/missed не переоткрываются после lower replacement. Quality/ret rejects до пригодной p2 не потребляют ногу. |
| T06 | `test-trendline`: числовой A0=120/B10=110, L20=100/L21=99, падающий close99.8→99.5 даёт crossover; неправильный single-level метод теряет его. `test-default`: exact L(prev/current) на реальном full fixture. |
| T07 | `test-trendline`/`test-matrix`: каждый prearm close, выше → missed; armed signal запрещён; equality/shadow не signal, следующий строгий crossover допустим. |
| T08 | `test-trendline`: armed low=p2 reject, subsequent low=p2 cancel; `test-matrix`: cancel побеждает одновременный trigger. |
| T09 | `test-trendline`/`test-matrix`: p2+79 signal, p2+80 expiry прежде p2 violation/trigger; terminal не сигналит повторно. |
| T10 | `test-context`: duplicate/out-of-order/NaN/zero/invalid OHLC errors, без silent cleanup. `test-incremental`: active gap → terminal data_gap, новый ATR warmup; historical insertion/revision запрещены. |
| T11 | `test-default`/`test-matrix`: T1/H1 every-prefix=batch historical events. `test-incremental`: exact sequential=batch; JSON restart на КАЖДОМ prefix для default и трёх full matrix fixtures; no_anchors/missed/consumed/new leg восстанавливаются, repeated delivery не даёт новых delivery keys. Config/corrupt key mismatch — error. |
| T12 | `test-baseline-invariance`: exact pinned whole HTML hash, Engine LONG/SHORT outputs off/T1/H1 одинаковы, inputs неизменны; Safety/retest/CCI pure contracts, candidate-only D1 fail-closed и healthy control. Engine/Safety/CCIFilter/EntryCore exact blocks неизменны. UI on/off неприменимо: G4 не реализован и не разрешён. |

Это конечная матрица регрессионных примеров, не математическое доказательство на любых OHLC. Parity ограничена указанными fixtures/seeded histories. Исторический D1 suite не переименован и не запускался с current в обоих аргументах: новый candidate-only test не утверждает воспроизведение defective historical baseline.

## Ручная арифметическая сверка

- Исходный default: p0=(20,79), A/p1=(32,141), p2=(56,99), B=(48,126). Уровень падает на15/16 цены/бар. На63 L=111.9375, на64 L=111; strict close crossover на64. Confirmation clocks A close36, B close52, p2 close60; раньше p2 недоступна.
- Full B-failure: B=(48,105), slope=−36/16=−2.25; на p2 bar56 L=87, close=100>87, поэтому missed. B40=133 могла бы дать другую линию, но после выбора B48 её не пробуем.
- Missing B: monotonic retracement32→56 не имеет внутреннего raw high. T1 no_anchors; H1 не требует B и остаётся пригоден.
- Replacement: первая low56=99, low72=95. Нога20→32 уже consumed. Новая нога72→88, p1=171 и p2 low100=129 имеет новый key; отсутствие внутренней B честно даёт no_anchors T1, а не потерю контекста.
- При исходных p0=79/p1=141/p2=99 ret=42/62; span=56−20=36. Равенства включены, соседние значения отсекаются по исходным правилам. Synthetic параметры не подбирались под рыночный исход.

## Reference restart: что именно реализовано

Collector принимает только closed бары, хранит всю принятую историю, повторно вызывает pure batch oracle, выдаёт лишь новые локальные delivery keys. Snapshot JSON содержит version/whitelist config/arm/bars/delivered keys; при восстановлении полностью пересчитываются context, consumed legs и terminal states, ключи сверяются. Unknown input fields не попадают в bars/config.

Это простой причинный reference: O(N²) при N одиночных доставках, не bounded/live collector. Нет файловой записи/atomic durable persistence/коррекции источника. Gap разрешён как data event и отменяет активный setup; backfill прошлой дыры/изменение уже принятого бара — явная ошибка, не тихая перепись. Терминальные dedup keys восстанавливаются только при сохранённом snapshot. G2 authoritative event IDs, schema/configHash, append-only JSONL и write-failure policy НЕ заменены этими локальными delivery keys. Их порядок между двумя streams не объявляется глобальным seq журнала.

## Неизменность и ограничения

HTML SHA-256 остаётся `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`. Только pure blocks исполнялись в Node vm, весь HTML не запускался; inline scripts только parse. G4/UI toggle, browser runtime и реальные отправки не тестировались, поскольку отсутствуют в scope.

G2 T13–T20, H0/native original stream, общий execution, G3 frozen dataset/costs/universe/split/holdout отсутствуют. Ни рыночных данных, ни PnL, ни net-quality claims. Следующий разрешённый по общему плану этап — G2, но текущая сессия останавливается для проверки G1 и сохранения запаса бюджета; не продолжать автоматически.

## Исправление по независимой проверке

Reviewer обнаружил ложноположительный higher-low assertion в первом пакете c78088e: одновременно проверялись p2.i===56 и p2.i===72. Это ошибка теста, а не доказательство higher-low invariance; прежнее утверждение о покрытии этой ветки было завышено. Исправление узкое, adapter/core/HTML не менялись. Новый тест требует raw low72=103, exact единственный context ноги20→32 с p2=(56,99), и совпадение p0/p1/p2/A/B/ATR/plan/config финального setup со snapshot на close60. Контрольная lower low72=95 требует exact eligible56 → leg_consumed72. После исправления весь run-g1.cjs повторён:7/7 exit0, hashes в evidence обновлены. G1 по-прежнему ждёт проверки, G2/G3 не начаты.
