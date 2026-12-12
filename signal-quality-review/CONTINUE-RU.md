# Продолжить аудит качества сигналов

## Начать здесь
1. Прочитать `REPORT-2026-12-12-RU.md`, `results/journal-summary.json`,
   `results/core-audit-tests.json`, `strategy-sources.md`.
2. Сравнить текущую ветку `scaeeer` с исходным снимком
   `77bc9209edc6d6e913d4bdaa06781c75d286b4fc`. Исполняемый код этим аудитом не менялся.
3. В фокусе отдельный `bybit-012-scanner-v1.3.0.html`, не смешивать с Python/P4.
4. Проверить SHA-256 пользовательской запущенной копии и запросить экспорт
   безопасных настроек (без токенов/Chat ID/прокси-паролей).

## Воспроизведение без сети
Нужны Python 3 (stdlib) и Node.js 18+ (stdlib), три исходных вложения в INPUTS.
Запуск из корня репозитория:

```sh
python signal-quality-review/scripts/analyze_journals.py --inputs INPUTS --out /tmp/scanner-audit-results
node signal-quality-review/scripts/audit_core.cjs bybit-012-scanner-v1.3.0.html /tmp/scanner-core-results.json
```

Скрипт анализа читает файлы только для чтения. Тест извлекает чистые Engine,
Safety, EntryCore из HTML в VM; остальной DOM/Telegram/WebSocket не запускает.
Результаты содержат 9 прошедших проверок, включая воспроизведение дефекта,
а **не** 9 исправлений. Seeded-синтетика — не backtest/оценка стратегии.

Исходные вложения не копировались в GitHub заново; имена, размеры и SHA-256
зафиксированы в results/journal-summary.json. Чужие исследовательские скрипты
не следует запускать на доверии: они короткие и доступны для просмотра.

## Нерешённое
- D1: разные замороженные окна записи и текущего collector могут дать ложный pass.
- Нет raw OHLC после пробоя/ленты/полного конфига — retest/outcomes не replayable.
- Все 7 retest confirmed без пригодного потока, причина задержки у всех 7.
- Нет доказанного преимущества фильтров или точного соответствия автору.
- Нет live Bybit/Windows/фоновой вкладки/прокси/Telegram-проверки этой итерации.

## Следующая ограниченная итерация (только после разрешения)
1. Сначала infrastructure-only фиксация coverage и расширение журналов.
2. Добавить регрессии смешанных cfg 120→30/30→120, restart, disconnect, sparse
   trades, capacity overflow, late candles, orderbook reset, delayed out-of-order
   сообщения. Ни missing, ни усечённый буфер не дают available=true.
3. Отдельно от исторического event snapshot проверять текущий quote/net R на
   decisionTime; не «исправлять» задержки молчаливым ослаблением freshness.
4. Сохранить совместимость старого breakout; комбинированный профиль только как
   отдельно названный и согласованный эксперимент, не скрытая замена.
5. Заранее заморозить критерии и временной holdout, собрать независимые данные.

Не совершать сделки/отправки Telegram и не изменять торговые коэффициенты без
отдельного запроса. Никаких credentials в документах, журналах или коммитах.
