# Новый результат: смешанные горизонты setup и trigger

2026-12-12. Проверены исходный ZIP main и overlay на `b54436ac4e9c0a203ceb219c029fc37abdf7c853`. Это **новый узкий offline diagnostic**, не повтор прежних coverage/ACK/stale исследований, не изменение production и не backtest доходности.

## Результат для решения

При определённом совместном snapshot реальные формулы могут объявить событие на close15с, используя ATR/setup из 7м свечи, которая закрылась **на 15с позже**. Раздельные freshness guards и equality guard async worker такого состояния сами по себе не отвергают. В согласованной синтетической OHLC-последовательности это меняет SL/RR одного и того же trigger; в явно экстремальном stress варианте — даже eligibility.

**Это не использование будущего относительно времени вычисления.** Все inputs уже известны в `now`. Это доказанный механизм смешения event-time horizons: интерпретация «сигнал/SL уже существовал на указанном close15с» не воспроизводится причинно на данных того close. Реальная частота, достижимость во всех live путях и эффект на качество сделок **не измерены**. Нельзя назвать этот результат доказанным live lookahead, repaint ранее сохранённой записи или ростом winrate.

## Где и почему

Ссылки относятся к `projects/bybit-scanner/implementation/` входного commit:

1. `server.py:1095–1105`, `calculate_snapshot`: агрегирует весь переданный minute snapshot и независимо передаёт bars15 в entry. Общий `as_of=trigger_close` не применяется.
2. `server.py:1118–1125`: minute freshness допускает 90с, seconds freshness 20с. В witness `now=45,361,000`, latest minute close `45,360,000`, latest15с close `45,345,000`: ages 1,000/16,000ms, обе проверки проходят.
3. `engine.py:182`: ATR рассчитывается по всему текущему setup history. `:243–246`: `setup.confirmed_at` — подтверждение wave/divergence, не maximum availability всех актуальных inputs/ATR. Поэтому это поле само по себе не описывает availability текущей версии setup.
4. `engine.py:265–267`: trigger проверяется лишь относительно этого `confirmed_at`. `:294–305`: ATR влияет на distance/zone/SL/RR. `:307–309`: event time остаётся старым close15с.
5. `server.py:1130–1151`: equality guard правильно отбрасывает изменившийся во время расчёта snapshot. **Не убирать его.** Но неизменный snapshot всё ещё может иметь разные последние close двух TF. В harness реальный AST `evaluate_async` проходит `start→computed→accepted_current` для всех шести случаев.

Отдельный `freeze_event` уже сохраняет `setup_last_complete_bar_close_at` (`server.py:235–238`), а MTF assessment имеет exact-call provenance. Это полезные существующие доказательства, не отсутствующие функции. Они не превращают inputs в доступные раньше их появления.

## Воспроизведение и числа

Файлы рядом: `causal_boundary_diagnostic.py`, `causal-boundary-result.json`. Из корня клона репозитория:

```sh
python projects/bybit-scanner/session-2026-12-12/causal_boundary_diagnostic.py --repo . --output /tmp/causal-boundary.json
```

Нужны только стандартный Python, исходный ZIP в корне и pinned overlay engine/server. Скрипт проверяет SHA256 всех трёх; извлекает только пять Python файлов в temporary directory, импортирует engine/dependencies и существующие synthetic fixtures. Из server AST исполняются только `calculate_snapshot` и `evaluate_async`; server module/constructor, DB, Bybit, Telegram и transport не запускаются. Внешней сети нет. Финальная persistence заменена наблюдением аргумента; strategy gates **не mocked**, defaults не изменялись.

Одна непрерывная 15с история агрегируется в настоящие 1м OHLC; никакого несовместимого искусственно подставленного higher-TF setup. До trigger все три сценария полностью одинаковы. Отличается лишь high последней15с свечи **после** trigger. Reference отсекает minute inputs по close≤trigger; current_mixed использует весь snapshot.

| Сценарий | Последний setup close минус trigger | ATR | SL | RR | Trigger |
|---|---:|---:|---:|---:|---|
| Causal reference, одинаковый для всех suffix | −405,000ms | 1.069612245 | 83.839558163 | 33.64802969 | да |
| Обычный suffix, current_mixed | +15,000ms | 1.045775510 | 83.843133673 | 33.92342028 | да |
| Suffix с high100, current_mixed | +15,000ms | 2.117204082 | 83.682419388 | 24.80000137 | да |
| Намеренно экстремальный high2000 stress | +15,000ms | 137.8314898 | — | — | нет, minRR gate |

Entry84.28, target99.1 и setup_id `long:43680000` одинаковы у положительных вариантов; `setup.confirmed_at=44,940,000` не меняется. Большие RR — свойство synthetic regression fixture, **не реалистичная оценка стратегии**. High2000 — механический stress, не заявление о типичном рыночном движении. Все шесть snapshot проходят фактический async метод в изоляции. Шесть boolean checks и compile check прошли; весь production suite заново не запускался.

## Что пока НЕ доказано — важная проверка до patch

`server.py:488–545` reconcile закрытых15с с минутой, `:1033–1035`/`:1112` candle_pending и finalizer `:1210–1231` уже защищают live путь. Finalizer закрывает15с с grace3с; reconcile также ждёт minute close+3с. Наш snapshot при boundary+1с находится внутри этой границы, но harness не воспроизводит всю WebSocket/queue/finalizer/DB историю. Вызов calculate/async с допустимыми полями **не является доказательством полной live достижимости**. Нет доказательства, что впоследствии этот alert будет отправлен: stale safety может его удержать, а dedup мог ранее сохранить setup.

Поэтому классификация результата: **подтверждённый условный event-semantics риск на границе detector API; live occurrence и бизнес-ущерб unknown**. Это важнее, чем скрыть ограничение ради громкого «найден lookahead».

## Приоритеты без слепой настройки фильтров

### P1 — закрыть causal contract и live reachability

До production patch сделать offline sequence harness реальных put/reconcile/finalizer/queue/evaluate/persist: minute first, seconds first, grace +0/+1/+2999/+3000/+3001ms; worker backlog и discard/requeue; пустой final15 slot и positive volume; pending/repair; dedup уже сохранённого setup. Никакой сети/отправки. Проверить отдельные clocks: trigger close, setup input max close, setup version observed_at, compute/accepted_at.

Измеримый выход: для каждого accepted persisted signal `setup_input_max_close − trigger_close`, доля положительных превышений, количество изменённых SL/TP/eligibility при common-cutoff reference; terminal classification всех сценариев. До запуска зафиксировать матрицу/clock/seed, не подбирать цены ради хорошей метрики. Если live путь невозможен, сохранить отрицательное доказательство и regression, а не менять логику.

### P1 — выбрать семантику, затем один минимальный patch

- **Trigger-time contract:** все setup/formula inputs отсекаются по causal availability≤trigger_close; replay именно этого immutable prefix. Не использовать лишь pivot confirmed_at как proxy всей setup version. Это может менять принятые события, требует regression, сравнения и одобрения.
- **Decision-time contract:** свежий setup допустим, но это решение на compute/detection, не ранее существовавший trigger-close сигнал. Сохранять input max available_at/decision_at отдельно; прошлый close остаётся reference price, не исполнимая entry. Это также выбор продукта, а не косметическое переименование.

Не внедрять без выбора. Простое «ждать новую15с» может потерять fresh-cross и усугубить уже известный latest-only coverage риск; не предлагать такой quick fix. Existing stale/ACK guards не ослаблять.

### P2 — проверить именно улучшение качества

После causal/reachability contract — один заранее заданный вариант против baseline на одинаковом event universe и chronological holdout, без future pivots и дообучения на holdout. Сначала author-label precision/recall/abstention, coverage и delay совместно; затем bid/ask/fees/slippage/funding и ambiguous SL/TP ordering для trade expectancy. Не настраивать ретест, ATR, minRR или TF по одному видео либо по этому synthetic fixture. Доказанного роста precision/winrate/netR в этой сессии нет.

## Продолжение и сохранение

Ранний проверенный documentation commit: `3cc03e0fbeadffebbf84b68f6535cf2919445b2a`. Этот отчёт, reproducible diagnostic и result должны быть сохранены в ту же рабочую ветку. Production/settings/main/PR/deploy/merge/trades не менялись. Следующей сессии начать отсюда, а не повторять AV acquisition или общий аудит. Исходный AV original audio + chart по-прежнему нужен для degree/anchors/entry sequence, но не блокирует указанную инженерную проверку.
