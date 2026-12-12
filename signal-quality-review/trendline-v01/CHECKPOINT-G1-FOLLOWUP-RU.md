# G1 WIP: default 4/3 causal fixture — 12.12.2026

Продолжение `4f6f8d145429947b40000d4869d855403ae98c64`. Кодовые модули не менялись. Добавлены только `fixtures/default-4-3.json`, `test-default.cjs` и этот checkpoint.

`node signal-quality-review/trendline-v01/test-default.cjs` — exit 0, stdout:

```
PASS default 4/3: exact full OHLC oracle, raw B40/B48 selects B48, confirmation close, T1 signal64/H1 pending, all prefixes, no fallback
```

Fixture содержит все 76 OHLC, config и вручную заданные линейные knots/ожидаемые точки. Default left=4/right=3; swing=9 специально изолирует raw highs от alternating chain (это тестовый, не рыночный оптимизированный параметр). Ожидается p0=(20,79), p1/A=(32,141), p2=(56,99). Внутренние raw highs: (40,133) и B=(48,126), выбрана последняя. A подтверждена close36, B close52, p2 close60; setup создаётся на баре59, armedAt=3600000ms. T1 signal на баре64, eventAt=3900000ms, L(prev)=111.9375 и L(current)=111; H1 остаётся armed. Каждый prefix даёт те же исторические события, без ранней доступности p2.

Дополнительный unit probe намеренно подменяет цену уже выбранной B на 105: setup отвергается `missed_before_armed`, более ранняя B не подбирается. Это проверка no-fallback в createSetup, НЕ ещё один full-OHLC fixture с причинно подтверждённой B=105.

## Статус gates и продолжение

**G1 НЕ завершён**, несмотря на четыре проходящих suites. Исходный `CHECKPOINT-G1-RU.md` остаётся действующим перечнем ограничений; из его пункта1 закрыт конкретный full-OHLC default4/3 пример с двумя внутренними B и точными временами, но не вся матрица T01–T12. Следующий шаг: расширить пороговые/first-p2 replacement/новая нога/полные B reject fixtures, затем последовательный incremental/restart контракт, отдельный baseline invariance contract. G2/G3 не начинать до полного G1 gate.

G2 ledger/schema/IDs/H0/common execution и G3 frozen market comparison ещё не реализованы. Рыночные данные не загружались, доходность не считалась. UI/исходный HTML/отправки не менялись.

Лимит сессии 400; учёт может существенно запаздывать. После предыдущего span по всему агенту с 10:41:02Z до10:46:35Z записано231 кредитов; финальный учёт уточняется отдельно. Сохранить этот checkpoint и остановиться с запасом, а не начинать G2.
