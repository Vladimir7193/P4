# Контрольная точка аудита правил — 11.12.2026

Аудит выполнен без изменения production кода, trading rules, queue, live, main/PR/deploy. Это продолжение прежних PROJECT-CONTEXT/CHECKPOINT/FINAL-VALIDATION, не их замена.

## Читать дальше

1. [RULES-AUDIT-2026-12-11-RU.md](RULES-AUDIT-2026-12-11-RU.md) — полная матрица source→code→unknown→acceptance и приоритеты.
2. [AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md](AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md) — URL/короткие выдержки и пределы первоисточников.
3. `results/rules-audit-2026-12-11/manifest.json`, `pure-tests.log`, `run_pure_audit_tests.py` — свежие 35 pure-module tests OK; не полный 457 suite.

Input code commit a4238df38bbf08260af0a736072a7fca2c01d724; стартовый documentation checkpoint 3806c8cb9a90fb1262d5f6147072b70eef1ee1f1. ZIP SHA256 совпал с PROJECT-CONTEXT. Полные сторонние извлечённые транскрипты не перепубликовываются: публичные ссылки, краткий digest, метод получения и SHA сохранены для provenance. Текст возвращён scraper; native caption track и авторская вычитка не подтверждены.

## Вывод и следующий шаг

Общая идея волн/дивергенции/наклонной поддержана ограниченными источниками; точная обязательная комбинация scanner не доказана. G1: 7м candidate MTF reference — последний 1м close, а observation bar_close — агрегированный 7м; текст ZIP неточен. G2: frozen setup prefix не содержит весь raw input позднего MTF enrichment. Это ограничения семантики/воспроизводимости, не доказательство плохой прибыльности/ошибки формулы. P3 strict влияет на уведомления, сохраняя baseline universe; P3 confirmed не означает author verified.

Рекомендуемое узкое решение: сначала согласовать observational G1-only schema/tests (разные price/time/TF reference), либо отдельно G1+G2 design. Сам reference и MTF hit не менять. Для signal-rule изменений сначала source-backed numerical examples с degree/availability и независимая отложенная оценка; текущие 100 candidates не tuning.

Не запускать server/START/BAT/shadow/Bybit/Telegram/proxy. Нет разрешения на trading formulas/filters, MTF reference change, main/PR/merge/deploy. Не заменять data/settings; SQLite migration/backup обязательны при будущих изменениях. На этом checkpoint дальнейшие code changes ждут отдельного решения.
