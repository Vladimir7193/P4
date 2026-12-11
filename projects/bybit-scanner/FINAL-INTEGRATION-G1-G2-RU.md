# G1/G2 integration — итог / продолжение 2026-12-11

**Только исследовательская ветка. НЕ готово к live/deployment. Работа остановлена по распоряжению coordinator из-за бюджетного лимита. Новых исследований не проводить без нового решения.**

База b4918b711def55ca0f44c8ce7773d1e73011daed; начальный checkpoint6a94d2310b99e66a7e93c0d22abb54121a29845a; code checkpointa1811aaac465d4708529d724a03cbfda74975581. ZIP+implementation overlay, не корневой исторический server.py.

## Сделано

Точные ordered native/recent t/o/h/l/c и price/direction/as_of, code SHA/runtime constants/grace/source/duration/acquisition metadata захватываются до to_thread; formula вызывается на detached objects. Новый immutable assessment/table, atomic result+evidence; operational timeout/error не выдаются за formula replay. Отдельные truthful setup и reference anchors, legacy null. Старые поля/цена reference/торговые функции/правила/очереди/TTL/retry/fetch не менялись. Existing evidence-export дополнен, новых endpoints/UI нет. Capture failure допускает расчёт без exact replay claim. Oversize/evicted evidence явно неполна/недоступна.

Retention:256rows x2MiB, <=512MiB logical JSON, НЕ SQLite-file/WAL bound и НЕ срок в днях. Large snapshot585304bytes выявил недостаточность начального512KiB cap, cap увеличен с пропорциональным снижением rows.

## Проверки и остаток

До изменений457tests OK11.504s. До последнего reviewer fix473tests OK12.341s (16new,210 differential subcases). Invariance PASS1490entry/150positive,864setup,680prefix,2frozen. После reviewer fix добавлен1 fault-injection test; конечный result смотреть results/integration-g1g2-2026-12-11/final-suite.log, не считать прежний473 доказательством последней версии. Manifest содержит hashes code/patch.

Reviewer нашёл новый evidence-specific failure мог завершить notifier. ДО остановки исправлено: rollback всей evidence transaction, fallback прежний небольшой result UPDATE+commit с явным capture=not_stored_observation_failure и null hashes. Фактического сохранения evidence не заявляет; fallback global DB failure по-прежнему может поднять ошибку, как старый result write. Добавлен injected INSERT abort test, проверяющий продолжение отправки. Независимый review этой финальной правки ещё НЕ выполнен. Отдельно tests crash моделируют close/reopen, не настоящий power loss.

Synthetic local benchmark: small80+80/0recent recording p50~4ms; large600+600/3000recent p50~94ms,p95~97–102ms против старого result UPDATE~0.1–0.2ms. Formula time исключено, среда temp filesystem/Python3.13.5/SQLite3.46.1. **Синхронная serialization/hash/SQLite нагрузка существенна и может задерживать event loop/notification.** Нет100pair/burst/live/целевого диска, нельзя считать deployment-ready. Полные числа benchmark.json; script tools/benchmark_mtf_snapshot.py. Не скрывать overhead.

## Следующему исполнителю

Сначала прочитать этот отчёт и MIGRATION-G1-G2-RU.md. Подтвердить финальный suite log и независимый review fallback. Проверить чистое применение regenerated observation.patch (сгенерирован, после финальной правки ещё не apply-tested) и rebuild prepare_worktree. Старый diagnostics/g1g2 harness извлекает AST прежних методов; после новых imports/init_schema требует отдельной адаптации перед повтором25research tests, они НЕ были повторены на новом overlay и НЕ заявлены как текущие. Full suite импортирует новый server offline с mock/loopback-only runner.

До любого live отдельно разрешить representative throughput/burst/retention/export тесты и deployment/migration; оценить асинхронный bounded writer без изменения порядка/atomicity. Backup/rollback план в отдельном документе. Не менять main/live/settings/data/торговые rules; не использовать текущие100candidates для tuning. Доходность/precision/recall/правила автора/live delivery/read/fill не доказаны.

Код/результаты доступны также /tasklet/drive/projects/p4/integration/; durable project context /tasklet/drive/projects/p4/README.md. Секреты не сохранены; preset удалён из temp test copies без чтения. Источник полномочий — coordinator thread a_e9nav1tse7y78rx5k3bx, implementation thread a_1qb6z7qfrtwgjxd62407.
