# Bybit Scanner — восстановленный контекст

Дата: 11.12.2026. Репозиторий Vladimir7193/P4, рабочая ветка `tasklet/event-semantics-latency-2026-12-11`. Восстановление выполнено через GitHub connection с commit `ad983615a21c89685922ba2b85dcfeceb07b5d5b`. Main: `b68017914d9ab689445f4c9de274b617609003f4`.

## Фактическое состояние

При начале этой сессии постоянный drive был пуст. Поиск доступной истории, включая classic и archived, прежней локальной копии не обнаружил. Три ожидавшихся документа PROJECT-CONTEXT, READ-ONLY-REVIEW-2026-12-11-RU, PROPOSED-SPEC-AND-VALIDATION-RU отсутствовали в полном дереве рабочей ветки (340 записей, без truncation); это не ошибка доступа. Вместо них обнаружен CHECKPOINT-RU.md и сохранённый implementation overlay. Их утверждения не принимались за завершённую проверку: overlay заново восстановлен и проверен.

База — `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip` из main, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Внутренняя папка `Bybit-Scanner-MANUAL-MTF`. Корневой исторический код repo не является этой базой и не заменялся. implementation — только overlay, не самостоятельная установка.

## Разрешённая работа

Этап A и измерительная часть C полного ТЗ (в чате названа B): различать кандидата, кодовый триггер, экспериментальные оценки, уведомление; сохранять доказательства, версии, времена, согласованные API/UI/экспорты и отдельный latency export. Кодовый триггер — не подтверждённая авторская сделка. Unknown остаётся unknown. Trades/закрытые свечи не дают достоверных bid/ask/depth, исполненной или исполнимой цены. Telegram API acceptance — не доставка, прочтение или исполнение.

Не менять trading logic/filter/formulas entry/SL/TP/P3/MTF, queue order/TTL/retry. Не добавлять новых сетевых запросов в продукт. Нет autoorders, live Bybit/Telegram/proxy, deployment/merge/main. Proxy credentials не использовать и не сохранять. 100 кандидатов не использовать как доходность или настройку. Не запрашивать утраченные README-results-RU.md/code-reconstruction-notes.md.

После дополнительного ответа пользователя «Я разрешаю» coordinating thread разрешил подготовить публикацию документации, patch, результатов и checkpoint только в рабочую ветку. Сам push требует отдельного tool approval. PR/deploy/merge/main не разрешены. Пользователь также потребовал сохраняться при расходе 300 credits; текущая сессия завершает checkpoint раньше порога.

## Продолжение

Читать [CHECKPOINT-RU.md](CHECKPOINT-RU.md), [FINAL-VALIDATION-2026-12-11-RU.md](FINAL-VALIDATION-2026-12-11-RU.md), [PROPOSED-SPEC-AND-VALIDATION-RU.md](PROPOSED-SPEC-AND-VALIDATION-RU.md). Актуальные результаты: `results/revalidated-2026-12-11/`, SHA в manifest.json. Старые results сохранены как исторические, не финальные. Patch накладывается `patch -p1` на внутреннюю папку проверенного исходного ZIP. Не запускать server.py/START/BAT или live shadow без нового согласования. Не подменять установленную data/settings.
