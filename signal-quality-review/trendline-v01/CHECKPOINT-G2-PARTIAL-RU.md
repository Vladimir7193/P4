# G2 — частичный offline checkpoint, 12.12.2026

Основа: G1 exact `4a72a8873001da2bdf82496d6ed4a3f3715a8873`, ограниченная приёмка G1 в `9cc20c8787cb22175869dd15b6faf53c3008f7af`. **G2 не объявляется принятым полностью. G3 не запускался.** Остановка для сохранения бюджета и независимой проверки, не новый запрос разрешения плана.

## Реализованный изолированный пакет

- `event-ledger.js`: whitelist config/payload, schema/version/hash/ID, setupId отдельно от runId, seq, strict JSONL reader, append+fsync, restart/import dedup, correction/supersedes новой записью. Partial/corrupt tail не чинится молча; ошибки записи делают run неполным. Не live storage и не UI cache. fsync локального файла не равен гарантии сохранности всего облачного/distributed стека.
- `research-execution.js`: frozen SL=p2−0.1ATR, TP=p2+1.618(p1−p0), ATR confirmation; только следующий open, open/adverse fill внутри плана, 80 свечей entry=1, stop-first+ambiguous, gap SL=min(open,SL), TP не лучше target, missing/unfilled/unknown/right_censored отдельно. Полный spread делится пополам на две стороны; adverse slippage и fee задаются отдельно; funding явно excluded. Расчёты на единицу позиции, не валютный/portfolio return. Intrabar touch time неизвестен: exitTime=null, известны exitBarOpen и время доступности результата по close.
- `native-research.cjs`: наблюдательные hooks в копии hash-verified pure Engine block; исходный HTML не меняется. Каждый вызов сравнивает полный native результат с неинструментированным Engine и падает при несовпадении. H0 riskEnabled=false, maxEntryATR=0, buffer=0; lifecycle остаётся native. H0 signal plan пересчитывается общей функцией. Baseline_native хранит отдельно original native observations/plan при явно указанном config snapshot, без research fills. Это не восстановление неизвестных пользовательских настроек.
- `compare.cjs`: только `purpose=synthetic_g2`, `synthetic=true`, `synthetic:` seriesId. Проверяет dataset hash/closed validation, module/baseline hashes, whitelist manifest/costs, conservative split purge при наличии. H0/T1/H1 используют общий execution. JSONL/manifest/summary/CSV и COMPLETE ledger hash; INCOMPLETE остаётся при ошибке. Уже существующий out запрещён. Никаких API/сети/UI/Entry/Telegram. Новый G3 dataset этим CLI пока намеренно не принимается.

## Воспроизведение

Из корня:

```
node signal-quality-review/trendline-v01/run-g1.cjs
node signal-quality-review/trendline-v01/run-g2.cjs
node signal-quality-review/trendline-v01/compare.cjs --manifest signal-quality-review/trendline-v01/fixtures/g2-manifest.json --out /tmp/p4-synthetic-new-output
```

Точные команды/stdout/exit codes/hashes в `G2-TEST-EVIDENCE.json` и `G2-TEST-RESULTS.txt`. G2 runner включает ledger, execution (**213 assertions**), comparator. Отдельный G1 runner не заменён/ослаблен.

Ручной контроль default fixture: p0=79,p1=141,p2=99; ATR на confirmation≈3.8324275357544573. SL≈98.61675724642456, TP=199.316. T1 signal index64, fill только index65 open; dataset заканчивается до полного 80-барного горизонта, поэтому right_censored, не timeout/zero. H0/H1 в исходном коротком fixture без сигнала. No-B fixture comparator требует T1 no_anchors, но H0/H1 coverage и signals остаются. Extended synthetic fixture проверяет H0 signals против exact Engine и все research arms против одного execution.

## Что ещё НЕ принято / риски

- T13/T14 имеют targeted synthetic coverage (roundtrip, corrupt/partial tail, short/failing write, schema/config/version, restart/dedup, secret canary, correction); это не полный security/storage аудит.
- T15–T18 покрыты отдельными 213 asserts, включая ручные costs, 79/80/81, stop/TP/ambiguous/gaps/missing; ещё нужна независимая сверка перед полной приёмкой.
- T19/T20 покрыты integration subset: native output parity на всех prefixes extended fixture; no-B/несовпадающие signals; common execution; повтор CLI побайтно; accounting signal=fill+unfilled, fill=resolved+unknown+censored; manifest hash/config whitelist, split-leakage/G3 refusal. **Нет основания заявлять полный G2/T19/T20 PASS.** Нужен независимый review всех ветвей comparator, ordering/identity/manifest, более полная матрица dataset accounting, latency/coverage и отказов IO на уровне CLI, plan-invalid/unknown-gap integration.
- T1/H1 denominators = first eligible legs; H0 native candidate versions плюс unique native eligible legs. Они не эквивалентны. Native aggregate rejected counts включают LONG/SHORT, как возвращает Engine; это НЕ LONG denominator. Pre-horizontal неподходящие native contexts не выдумываются из signals.
- Matched coverage сейчас только количество общих leg keys и unmatched, не полноценный paired outcome/uncertainty report. Summary причины и per-arm counts не заменяют требуемую финальную исследовательскую отчётность. MAE/MFE, latency distributions/uncertainty пока не реализованы; не подменены нулями. Не складывать R overlapping trades в доходность.
- Reference incremental collector G1 не подключался к журналу. CLI делает новый offline run, restart ledger API требует заранее сохранённого manifest; нет live recovery/import UI/автоматического восстановления неполной записи.
- Нет frozen market dataset/costs/universe/holdout. Конкретные costs в fixture — синтетический тестовый выбор, не биржевая оценка. Рыночных PnL/качества/авторского соответствия/production claims нет. Исходный HTML SHA256 остаётся `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`.

Следующий шаг: review exact committed artifacts и закрытие перечисленных G2 acceptance gaps. Только затем решать G2 gate; G3 требует отдельно frozen пригодных данных/издержек/holdout, уже в разрешённом offline scope. G4/UI/live по-прежнему запрещены.
