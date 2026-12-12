# G1: расширенная матрица и reference restart, 12.12.2026

Продолжение exact HEAD `9e481c30d048af05760c43e04de0ad432177bae5`; перед работой branch head совпадал, compare identical. Разрешение G1–G3/H1 не расширено. **G1 ещё не объявлен завершённым; G2/G3 не начаты.**

Добавлены `test-matrix.cjs`, `incremental-replay.js`, `test-incremental.cjs`.

В Node v26.12.1 обе новые команды дали exit 0:

```
node signal-quality-review/trendline-v01/test-matrix.cjs
node signal-quality-review/trendline-v01/test-incremental.cjs
```

Матрица проверяет inclusive ret/span/swing/quality и соседние отказы; полные OHLC B=(48,105) → missed_before_armed без fallback, no B (T1 reject/H1 armed), equal-A/dual high exclusion; lower p2 replacement consumed, higher low не заменяет native low, новая нога p0=72/p1=88/p2=100; prearm closes, cancel/expiry priority 79/80; T1/H1 prefix replay.

Reference collector сохраняет все closed OHLC и переигрывает pure batch oracle: намеренно O(N²) при одиночной доставке N баров, НЕ live collector. Проверены exact sequential/batch results, JSON restart на каждом prefix, terminal delivery-key dedup, repeated delivery, unclosed updates, config mismatch, corrupt keys, historical revision/insertion rejection и gap cancel/ATR reset. Snapshot восстанавливает вычисленное состояние/consumed legs из всей истории. Это НЕ authoritative JSONL, не durable storage и не финальные G2 event IDs. Локальные delivery keys детерминированы и namespace содержат config/arm/version; G2 schema/hash/ledger остаются отдельной задачей.

Исходные adapter/core/HTML не менялись. Начальные ошибки новых assertions были в тестовой конструкции (efficiency>1 — invalid config; monotonic close не давал efficiency<1; swing p1 threshold не гарантировал пригодную p2). Исправлены fixtures/assertions согласно исходному контракту, торговые правила не менялись.

Следующий шаг: candidate-only baseline invariance/D1 и финальная карта покрытия T01–T12. Не выдавать этот промежуточный checkpoint за технический GO. Рыночные данные/доходность/UI/отправки отсутствуют.
