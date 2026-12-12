# Качество сигналов: что уже есть и что проверять следующим

Дата12.12.2026. Код сверялся в bundled `core` на b0fa00c; исследовательский bridge исправлен в73a36b6. Ниже **факты реализации**, не подтверждённая точная стратегия Игоря Андреева.

## Уже фильтруется
- `engine.py:setup_7m`: подтверждённые чередующиеся pivots/геометрия пяти волн, возраст сетапа, CCI-дивергенция между волнами3 и5, готовность CCI/ATR и непрерывность нужной истории; историческая зона у экстремума5; отмена сетапа закрытием за экстремумом5. В режиме oscillator-pivots требуется regular divergence точно на выбранных волнах3/5.
- `engine.py:entry_15s`: непрерывный suffix закрытых15с, вход после подтверждения7м; подтверждённые локальные pivots, опционально локальная пятёрка (`require_local_five`), направленная наклонная и свежий close-cross; ограничения расстояния от зоны и close внутри зоны с tolerance; положительные risk/reward и `min_rr` до цели волны4.
- `server.py:evaluate/capture_entry_context`: ready/history/clock/freshness, continuity holds, только известные revisions на decision time, замороженные правила/срез, revalidation generation/boundary/inputs. После reconnect/reset нужны новые доступные данные, не подстановка будущего.
- `stale_delivery.py`: TTL90s, stop/target veto по наблюдённому prefix, gap/unknown guards; касание обоих уровней не превращается в известный порядок исполнения. В research вызывается shadow helper, **не полный notifier**.
- Research adapter дополнительно требует4500minute+240fine в текущем непрерывном окне; это консервативный исследовательский профиль, не авторское правило. Сохраняет shadow R/R по текущему bid/ask с комиссиями/проскальзыванием как сценариями.

## Приоритет оставшихся quality gaps

**1. Сначала измерить исполнимость исходного сигнала — наиболее конкретный следующий эксперимент.**
Факт: detector считает R/R от закрытия15с, shadow считает от текущей executable стороны BBO. Синтетически доказано достижимое расхождение «baseline helper eligible / current R/R rejected». Рыночная частота неизвестна; новый reject-filter пока не включать.

Эксперимент: на стабильном хосте до начала зафиксировать один symbol/universe, hash сборки, ≥1ч непрерывного post-reset fine warmup+4500closed-minute history, затем неизменное30минутное evaluation window; thresholds/cost scenarios не подбирать по результату. Сохранять **все** baseline кандидаты и независимый expected-close ledger. На каждом frozen event сопоставлять baseline-helper verdict и shadow net R/R на свежей BBO с ticket/event/generation/prefix identity. Для полноценной доставки измерять после настоящих awaits/enrichment в отдельно изолированном shadow harness, без отправки. Считать количество baseline positives, долю changed verdict, quote-missing/stale/unknown, spread, age и latency distributions. Неполный прогрев/сбой — invalid/censored, не отсутствие сигналов. Уровни/издержки/периоды явно указать; не считать эти метрики precision/recall или PnL. Original/candidate paired replay — отдельная обязательная проверка до claims об улучшении.

**2. Проверить смысл триггера, затем один отдельный holdout.**
Факт кода: локальный fresh close-cross есть, отдельного обязательного retest-state в `entry_15s` нет. Гипотеза: корректно определённый авторский retest/последовательность линий или вложенность мини-пяти могут уменьшить плохие сигналы. Это НЕ установленный дефект и НЕ основание включать фильтр сейчас. Из старого частичного AV handoff видно, что exact anchors/два пробоя/обязательность retest не подтверждены. В этой сессии YouTube/AV заново не изучались. Следующий источник — непрерывный original AV0:10–1:35 видео `3ST1jeb3tI4`, речь+график+время доступности опор. Сначала спецификация и adversarial/no-lookahead controls, потом один preregistered holdout с unchanged baseline.

**3. P3/встречная ликвидность/дополнительные MTF условия — только раздельные гипотезы.**
P3 существует в core, в research strict=False; нельзя говорить «старшей линии нет» или незаметно ужесточать research. Прежде чем добавлять любой фильтр, подтвердить правило и исследовать сохранённые baseline positives/unknown. Не смешивать три гипотезы и не оптимизировать пороги на holdout. Нужны независимые labels/оценка пропущенных возможностей; меньше алертов само по себе не означает лучшее качество.

**4. Достоверность данных/доставки — prerequisite для1–3.**
ACK/bootstrap/reset/status исправлены, но live и Windows acceptance остаются открыты. Direct public smoke12.12 завершился HTTP403 ещё на `/v5/market/time`; WS/ACK/bootstrap не достигнуты. Нужен разрешённый работоспособный маршрут/стабильный хост, затем public-only smoke, Windows setup/unpack/export, endurance и immutable input/replay conformance. Не обходить ограничения биржи и не включать notifier/торговлю.

## Безопасная точка продолжения

Прочитать `REVIEW-CHECKPOINT-RU.md` и `LIVE-SMOKE-RU.md`, перепроверить HEAD и логи. Следующее техническое действие — согласованный доступ к public endpoint на подходящем хосте и smoke до ACK+history; следующий **эксперимент качества** — пункт1, не произвольное ужесточение правил. При отсутствии сети/author evidence продолжать offline conformance, а не придумывать рыночные результаты.
