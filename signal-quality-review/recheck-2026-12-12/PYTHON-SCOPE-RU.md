# Независимая offline-проверка Python/P4 — 12 декабря 2026

## Область и воспроизводимость

- Репозиторий `Vladimir7193/P4`, запрошенная ветка `scaeeer`; неизменяемая база: **917d6e2eecdc0af29be25c04136e9cfbaee35903**.
- Проверены Python-ядро, все корневые `test*.py`, `self_check.py`, зависимости, P3/P4 handoff и ограниченные исходные документы. Получен 51 файл; для всех 51 вычисленный Git blob SHA совпал с деревом pinned commit (`integrity.json`).
- Исходники сохранены без исправлений в соседней папке `../python-baseline/`. Ничего не отправлялось в GitHub, рабочий production-код не менялся. Исполнение — на копии `/tmp/p4-python-baseline`, не запуск приложения/сканирования.
- До исполнения просмотрены сетевые/процессные вызовы тестов и импорты. Серверные тесты используют mock-транспорты и loopback HTTP. `test_plan_tracker.py` запускает локальный Node-тест; его зависимости — `node:assert/strict` и локальный `plan-tracker.js`. Точка запуска сервера находится под `if __name__ == '__main__'`.
- Дополнительная audit-обвязка `offline-socket-guard.py` через `sitecustomize` запрещала внешние Python socket connect/DNS, оставляя loopback для локальных HTTP-fixtures. Это не изменение репозитория и не OS-level sandbox. Живые Bybit, Telegram, proxy и сделки не вызывались. Новое внешнее исследование/просмотр видео не выполнялись.

## Что действительно выполнено сейчас

Среда: Python **3.15.1**, Node **v26.12.1**; пакет `aiohttp` отсутствует и в этом Python, и в системном Python 3.13. `requirements.txt:1` требует `aiohttp>=3.11.0,<4.0.0`. Пакеты без разрешения на сетевую загрузку не устанавливались.

### 1. Полная попытка unittest discovery

Рабочий каталог: `/tmp/p4-python-baseline`.

```sh
PYTHONPATH=/tmp/p4-offline-guard python -m unittest discover -v
```

Результат: **Ran 236 tests in 2.654s; FAILED (errors=6)**, exit 1. Из них 230 успешно исполнившихся тестов, шесть синтетических `_FailedTest` — ошибки импорта из-за отсутствия `aiohttp`:

- `test_p2_integration`
- `test_server`
- `test_server_release`
- `test_telegram_proxy`
- `test_ui_server` (fixture-модуль, сам по себе не класс unittest)
- `test_wave_integration`

Это **не шесть ошибок торговой логики**, но и не успешный полный прогон. Raw log: `unittest-raw.log` (в начале также записаны версии и локальный импорт dependency).

### 2. Явный dependency-free набор

```sh
PYTHONPATH=/tmp/p4-offline-guard python -m unittest -v test_divergence test_engine test_engine_release test_p2_grammar test_p3_measurements test_p4_zones test_plan_tracker test_wave_analysis test_wave_complex test_wave_context test_wave_ending test_wave_expanding_leading test_wave_leading test_wave_leading_53535 test_wave_levels test_wave_tree
```

Результат: **Ran 230 tests in 2.511s; OK**, exit 0; failures=0, errors=0, skips=0. Raw log: `core-unittest-passing.log`. Одна Python-проверка здесь запускает локальную Node-регрессию; поэтому 230 нельзя называть 230 независимыми проверками торговой эффективности. Ранний промежуточный набор, ошибочно включавший aiohttp-зависимый `test_p2_integration`, сохранён отдельно как `core-unittest-raw.log`: 231 loader/test entries, errors=1.

`self_check.py` прочитан, **не исполнялся**: он требует отсутствующий aiohttp и повторно запускает полное discovery (`self_check.py:20–25,48`). Старое число **«288 Python / 81 JS / 59 Chromium; self-check 0»** в `START-P4-NEXT-RU.md:24–25` относится к прежней сборке/окружению. Оно не является результатом текущего аудита. Chromium, Windows/BAT, production-поток, доставка Telegram, прибыльность/precision сигналов сейчас не проверены.

## Четыре подтверждённых вывода

### 1. Авторский баланс действительно не реализован; FVG не является его заменой

`wave_analysis.py:1048–1063` возвращает `zone_policy.author_balance.status='unresolved'`, `formula=None`, `zones_produced=False`, причина — непроверенные авторская конструкция и chart anchors. `liquidity_evidence` прямо не подтверждает заявки, стопы, ликвидации или отсутствие сделок.

В `wave_analysis.py:1025–1038` зоны строятся по OHLC: adjacent price gap сравнивает соседние бары, FVG — первый и третий. В определении каждой зоны `proves_no_trades/proves_orders/proves_stops/proves_liquidations/is_author_balance=False` (`:851–884`). «Заполнение» — directed wick reach, а не объём торгов или доказанное прохождение всех цен.

Новая исполненная проверка: `test_p4_zones.py:125–138` прошла, включая `unresolved`, `None`, отсутствие balance-зон и отрицание реальных liquidity-доказательств. Тест `test_definition_is_frozen_after_later_candles` (`:118–123`) также прошёл. Это проверяет честность формата/арифметики, **не соответствие авторской формуле**.

### 2. Elliott grammar/ranking — не вероятность успеха и не полная валидация Эллиотта

В проверенных `wave_analysis.py`, `wave_context.py`, `wave_grammar.py` нет калиброванного числового «grammar score» или вероятности сделки. Используются структурные статусы и лексикографический порядок. `wave_context.py:79–99` сортирует по internal support, candidate status, числу anchors, свежести, ID и прямо называет это display preference, not confidence; `status_promotion=False`.

`wave_grammar.py:51–73` проверяет целое совместимое назначение составляющих; поиск ограничен 128 вариантами. Недостающие детали/исчерпание бюджета оставляют `unresolved`, а не доказанный отказ. `wave_analysis.py:405–412,419–421` описывает sampled tree и сохраняет `fully_validated=False`; отсутствие поддержанного варианта не опровергает другие pivot selections/разметки. Арифметические измерения также явно не означают success probability (`:597–598`).

Следствие для качества: ни `candidate`, ни первый в ranking не следует показывать как «вероятность отработки X%» без отдельной out-of-sample калибровки по заранее заданному исходу.

### 3. Research-overlay P3/P4 отделён от фактического автоматического фильтра входа

`server.py:422–432,434–476` получает автоматический setup из `engine.setup_7m`, затем `engine.entry_15s`; волновая grammar/P4-зоны в этом пути не участвуют. `server.py:859–870` вызывает wave-анализ в chart snapshot и прямо отмечает: higher context только аннотирует и не участвует в automatic entry rules.

Фактический engine по умолчанию: CCI20/hlc3, `price_waves`, pivot wing 2, историческая зона с ATR-допуском, min R/R=1.5 (`engine.py:11–28`). Setup требует пятиволновку, CCI-дивергенцию между price-pivot волнами 3/5 и историческую зону (`:171–241`). Entry требует локальную 15s-структуру, закрытый пробой наклонной, ограничение удаления от зоны, ATR-stop и цель волны 4 (`:244–303`). Эти инженерные параметры нельзя без доказательств назвать параметрами Игоря Андреева.

Есть важное различие: `wave_analysis.py:652–662` оставляет **авторские** trade confirmation и sloping trigger unresolved/null, тогда как `engine.entry_15s` уже содержит **экспериментальный** close-cross наклонной и маркирует результат «не точная копия авторских скриптов» (`engine.py:302–303`). Это не противоречие исполнения, а два разных уровня доказанности. Ужесточение grammar-overlay само по себе не изменит поток сигналов engine.

### 4. Исходная верность стратегии не доказана нынешним тестовым успехом

Сам engine обозначен как deterministic research rules, not replica (`engine.py:1–4`). Уровни overlay с коэффициентами помечены research assumptions, не извлечёнными из видео правилами (`wave_analysis.py:751–754,766–772`).

Исторический `ELLIOTT-SOURCE-FACTS.md:9–16` сообщает об извлечении transcript, но не о выверке аудио/графиков; `:18–23` требует совместно рассматривать контекст фраз о двойных зигзагах. Это **утверждения старого документа**, не повторно выполненный просмотр. Общие правила Waveopedia/StockCharts не доказывают идентичность персональному торговому алгоритму. Текущий код сохраняет эти ограничения в unresolved-метаданных; восстановление author balance/anchors и source-to-rule mapping остаётся отдельной работой.

## Приоритетные следующие шаги без изменения production-логики

1. В отдельном окружении установить declared dependency и повторить полное discovery/self-check; зафиксировать Python/aiohttp/Node версии. Нынешний блокер — окружение, не доказанный regression.
2. До утверждения «копия стратегии автора» составить таблицу: конкретное видео/таймкод/anchor → проверенное правило → его код/тест; баланс и авторские триггеры оставить unresolved до этой проверки.
3. Для оценки сигналов отдельно определить заранее horizon/entry/exit/fees/slippage, исключение look-ahead и out-of-sample-разделение. Прошедшие unit-тесты доказывают лишь проверенные инварианты, не положительное матожидание. Не менять фильтры на основании непроверенного grammar-score.
