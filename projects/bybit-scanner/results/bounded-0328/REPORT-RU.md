# Ограниченный synthetic scheduler/telemetry опыт

12.12.2026. База source HEAD `5c0712bd13412abe08aed292a39e72c8e567ea43`. Метод: `harness.py`, результаты36 arms `results.json`, независимый denominator и raw timings `all-events.csv` (SHA256 в results). Scanner/source/tests не менялись. Нет реальных feeds/уведомлений/торговли. Код исполнения ограничен reviewed ScanObservation и AST-extracted queue_symbol/scan_worker; evaluate callback мгновенная заглушка. Connect/connect_ex/sendto/DNS заблокированы. Первичная попытка остановилась на локальной self-pipe asyncio; исправлен только guard harness.

## Дизайн и результат

1/25/100 symbols ×90 закрытий, distributed (join после каждого close) против намеренного coalesced3 (три close до yield), telemetry OFF/ON, три повтора с чередованием порядка. Warm-up нет: first registration и retention включены. Никакого ускоренного воспроизведения реального wall-clock рынка: это saturation/mechanism harness.

| Symbols | Generated/arm | Accepted distributed | Accepted coalesced3 | CPU median OFF→ON distributed, ms | CPU median OFF→ON coalesced3, ms |
|---|---:|---:|---:|---:|---:|
|1|90|90|30|1.177→6.035|0.535→3.728|
|25|2250|2250|750|28.662→895.647|8.749→583.396|
|100|9000|9000|3000|112.723→9114.247|27.791→5959.521|

При100 symbols telemetry удерживает4096 из9000 identities, evicted4904. В coalesced3 учитывает6000 superseded_before_start. Внешний CSV denominator не теряется при eviction. OFF/ON accepted identity hashes совпали во всех18 парных сравнениях; duplicate accepted identity отсутствует.

Положительные synthetic labels заданы как round mod3==1: distributed принимает все, coalesced3 — ни одного. Это **намеренно adversarial пример**, не actual detector recall и не оценка частоты рыночных пропусков. Он показывает, почему 33.3% общего callback coverage может скрывать0% выбранного однобарного subset.

Median по трём runs условного p95 available→callback-start при telemetryON: distributed0.082/0.717/1.351ms для1/25/100; coalesced3 0.079/9.519/67.932ms. Пропущенные closes не включены в latency, но явно присутствуют в denominator. Быстрый subset не означает отсутствие потерь.

## Интерпретация и границы

На данном saturation workload настоящий telemetry class заметно увеличивает CPU; это основание для отдельного profiling/изоляции, не production SLA и не доказательство реальной перегрузки100 пар. Здесь два register на обработанный close (schedule/start), bounded rows и full retained scan влияют на стоимость. Не уменьшать guards/TTL и не включать catch-up sends по этим цифрам.

Полный предложенный detector/gate/SQLite/enrichment/attempt/ACK workload **не выполнен** из-за остатка общего бюджета380; не проверены restart/churn/faults, steady-state warm-up, actionability и торговые формулы. Три повтора — descriptive numbers без статистического causal/generalization claim. Следующий отдельно согласуемый шаг — profile register/retained-row passes и реальный reviewed detector workload на том же независимом universe; никакой рыночной доходности этот опыт не устанавливает.

Запуск воспроизводится `python harness.py` при наличии pinned review-input/implementation рядом с results tree. В GitHub для воспроизведения сохранить source path layout либо восстановить два pinned input files; не запускать scanner/server. Все raw timestamps относительные monotonic ns, результаты конкретного окружения в JSON.

Последний all-thread recorded расход374 на общем окне03:21:41Z..2026-12-13T00:00:00Z до финального сохранения; лимит не сбрасывался. Результат сохранён локально, GitHub публикация требует отдельного approval.
