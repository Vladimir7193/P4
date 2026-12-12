# Как улучшать именно качество отбора сигналов

Короткое дополнение к ACK fault review. Ниже **кандидаты для проверки**, не обещание повышения доходности и не инструкция изменить production.

## Три наиболее обоснованных направления

1. **Структура/вложенность волн и выбор anchors.** В тексте первичного примера автора описаны локальные пять субволн внутри старшей пятой; scanner использует confirmed pivots, optional local-five и последние опоры (`implementation/engine.py:269–280`). Наличие local-five ещё не доказывает верную степень и вложенность. Сначала сравнить реально выбранные anchors с независимыми causal labels; только затем исследовать structural constraint. Риск: более строгий фильтр уберёт хорошие сигналы и задержит подтверждение.
2. **Подтверждение наклонной: fresh cross против retest/two-line sequence.** В доступном ранее transcript примере есть local breakout/retest/старшая линия; кодовый entry path проверяет одну выбранную линию на последней паре closed bars (`engine.py:285–291`), без отдельного retest state. Это различие примера и формализации, **не доказанный универсальный закон автора**. Минимальная ablation: baseline против одного заранее точно определённого retest варианта на одинаковых episodes. Проверять precision **и** recall/coverage, confirmation delay, executable entry и opportunity cost, не только win rate.
3. **Контекст цели и отказ от неясного сетапа.** Фиксированный wave target/ATR stop/minRR (`engine.py:294–306`) не тождественны discretionary exit/cluster context/паузе автора. Сначала размечать completed/ambiguous/invalid setups и semantics target; проверить calibration/abstention. OHLC MTF-аннотация не footprint/orderflow. Не заменять её выдуманным volume threshold; price-level cluster feature требует других данных и отдельной спецификации.

Источник сопоставления: `YOUTUBE-SOURCE-CODE-MATRIX-RU.md`, пример https://www.youtube.com/watch?v=3ST1jeb3tI4 — прежний отображённый transcript, не audiovisual proof. Свежий scrape настоящего этапа дал только metadata, не транскрипт. Универсальные CCI20/RSI, 15с/7м, ATR или RR числа автора не установлены. Автоматическая замена CCI на RSI либо обязательный MTF/P3 gate сейчас не обоснованы.

## Самый маленький честный первый dataset

**Pilot для спецификации/разметки, не для доказательства lift:** заранее выбрать несколько непрерывных отрезков разрешённого первичного материала и взять *все* содержащиеся setup episodes, включая no-entry/неясные/неудачные, а не только прибыльные примеры. Ориентир 20–40 episodes удобен как ограничение труда, **не статистически обоснованный размер выборки**. Если нет отрицательных/неясных случаев, корпус непригоден для precision/recall.

Два независимых разметчика, ослеплённых к scanner output и будущему исходу; фиксировать symbol/date/exchange/TF, degree/anchors, earliest available_at, trigger/retest, invalidation, target/SL и disagreement/unknown. Сначала оценить возможность согласованной формализации. Видео с недостаточной шкалой/историей не превращать в точные ценовые labels.

Метрики pilot: доли known/unknown/disputed, agreement по anchors/trigger, confusion на заранее valid labels, precision/recall и coverage отдельно, задержка подтверждения. На этой фазе не считать PnL из заявленной автором прибыли. Размер полноценного holdout выбирать после pilot по числу независимых setups, базовой частоте и заранее минимально полезному эффекту, а не обещать значимость на 20–40 примерах.

**Проверка реального торгового lift — второй dataset:** непрерывная causal история с frozen point-in-time universe, 15с/trades + native TF и available_at; при одних 1м OHLC путь 15с не восстанавливать. Chronological development→validation→untouched holdout, purge/embargo, одна preregistered ablation. Метрики: net expectancy/R, drawdown, MAE/MFE, turnover, precision/recall относительно заявленного контракта, capture/latency/unknown, uncertainty с кластеризацией symbol/day/setup; fills после latency со spread/fees/slippage/funding. Оба касания в одной OHLC без пути — ambiguous.

## Порядок решения

Сначала устранить подтверждённые delivery liveness/status gaps из `REPORT-RU.md` отдельным согласованным patch и проверить causal coverage. Затем pilot labels → выбрать **одно** структурное правило → зафиксировать спецификацию/метрики/минимальный эффект → historical validation. Исследовательский per-close replay не даёт права отправлять исторические catch-up entries как новые сделки. Нулевой/неопределённый эффект — основание оставить правила без изменений.
