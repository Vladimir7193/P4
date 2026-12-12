# Offline Trendline v0.1 — G1 WIP checkpoint, 12.12.2026

Разрешение: commit `f19a4e8166c60601792ef04b28350baae007314b`, G1–G3 с H1. Эта поставка — **частичный G1**, НЕ завершение T01–T12 и НЕ разрешение переходить к G2/G3.

## Изменения

Только новые изолированные файлы в `signal-quality-review/trendline-v01/`:

- `context-adapter.js`: строгая валидация OHLC/порядка, explicit asOf и closed-only, ATR gap-reset, native alternating-chain/swing/geometry/quality/p0-validity до горизонтальных gates, отдельные raw highs с confirmation clock, first eligible p2 и consumed legs.
- `trendline-core.js`: pure LONG T1 и согласованный H1, freeze, раздельные времена L(prev/current), next-bar-only crossover, cancel/expiry priority, общий frozen reference plan. Без DOM/часов/сети/хранилища/отправки.
- `baseline-loader.cjs`: проверяет точный SHA-256 исходного HTML, уникальные markers и исполняет только Engine block в Node vm. Никаких правок/запуска целого HTML.
- Три теста и числовой JSON oracle T06. `test-parity.cjs` инструментирует только hash-checked pure block для наблюдения контекста ДО горизонтальных gates, не меняя native alternating-chain; это не replacement production engine.

## Что запускалось

Из корня репозитория (Node.js v26.12.1):

```
node signal-quality-review/trendline-v01/test-context.cjs bybit-012-scanner-v1.3.0.html
node signal-quality-review/trendline-v01/test-trendline.cjs
node signal-quality-review/trendline-v01/test-parity.cjs bybit-012-scanner-v1.3.0.html
```

Все три завершились exit 0. stdout: `TEST-RESULTS.txt`. Ручной context oracle: p0=(bar16,90), p1=(bar20,120), первая p2=(bar24,100), confirmation bar25, armedAt=26*60000. T06 oracle: A=(0,120), B=(10,110), L20=100, L21=99, close20=99.8, close21=99.5 → crossover. Это unit oracle, не полный fixture причинной доступности B.

Первый запуск state test выявил лишнее `type:undefined`, исчезавшее при JSON snapshot; поле удалено, повторная snapshot transition проверка проходит. Торговые правила и ожидаемые ответы тестов ради pass не менялись.

Исходный HTML SHA-256: `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e` (blob GitHub `bccc8f83eca6b8e1cd588ad3ea63b9ce7aff3d4a`). Исходный файл не включён в изменения.

## Что ещё НЕ доказано / следующий шаг

1. Довести T01–T12 до полной матрицы, а не считать три pass полным gate: нужны вручную сверенные full OHLC fixtures с несколькими внутренними B, отсутствием/failure последней допустимой B без fallback, freeze первой p2 при заменах/новой ноге, всеми геометрическими/пороговыми границами и default left=4/right=3.
2. Полный incremental/restart collector с последовательным ingestion/dedup ещё не реализован: сейчас есть batch replay и snapshot одного setup. Prefix replay проверен, но это не эквивалент полноценной restart persistence. `stepSetup` предназначен для последовательного вызова из replay, не свободной доставки произвольных индексов.
3. Проверить отдельный baseline invariance contract для затронутого scope; исходный hash гарантирован, но полные Safety/CCI/Entry регрессии этой поставкой не запускались. Нельзя называть это T12 pass UI on/off, UI в разрешённом scope отсутствует.
4. Только после полного G1 gate — G2: authoritative whitelist JSONL/schema/configHash/stable IDs, H0/native original stream и общий execution, write failures/accounting, T13–T20. Эти модули ещё не созданы.
5. G3 не начат: рыночный dataset/universe/costs/split/holdout не выбраны, market API не вызывались, статистики доходности нет. Без frozen manifest и пригодных данных не публиковать net/quality claims.

Экспериментальный HTML/UI, live и любые внешние отправки отсутствуют. Исторические документы не перезаписаны. Это проверяемый WIP для продолжения, не релиз.
