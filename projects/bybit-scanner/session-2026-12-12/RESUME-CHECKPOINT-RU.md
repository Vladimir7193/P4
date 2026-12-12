# Возобновление исследования качества сигналов

Дата: 2026-12-12. Входной commit: `b54436ac4e9c0a203ceb219c029fc37abdf7c853`.
Ветка: `tasklet/event-semantics-latency-2026-12-11`. Этот этап не меняет production, настройки, торговые формулы, доставку и не выполняет deployment/merge/торговлю.

## Проверено к раннему checkpoint

- Последние `RULE-VERIFICATION-PARTIAL-MEDIA-CHECKPOINT`, `RULE-VERIFICATION-STAGE1`, `READ-ONLY-REVALIDATION-2026-12-12-0321` и source matrix прочитаны. Прежние 501 тест и выводы не выдаются за новые результаты.
- Исходный ZIP из main заново скачан через GitHub; размер 11 823 313 bytes, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`. Его исторический root и implementation overlay не являются одним артефактом. Overlay engine на входном commit: SHA256 `f55f4fcfb4c8eb8f2cdc904460afb2341dca08a9353345cec3571614f7601f6e`, Git blob `94b66c3c8338c0aa5648c308b468ef9cbbb7b538`; AST parse успешен.
- Частичный старый AV clip 0:49–1:15 не включён в дерево GitHub входного commit; прежний handoff прямо называл его локальным. В этой сессии этот файл не восстановлен, его содержимое не проверено. Не приписывать новому этапу прослушивание оригинальной речи.
- Страница https://www.youtube.com/watch?v=3ST1jeb3tI4 снова даёт текст и metadata одновременно с error marker. Описание подтверждает пример 1м/5м и локальные мини-волны, но не точные anchors, обязательный retest или универсальную формулу входа. Перевод/описание не заменяет оригинальные звук и график.

## Следующий ограниченный результат

Не повторять обзор всего канала. Найти узкую причинную границу в actual ZIP+overlay, воспроизвести независимым offline diagnostic без сети и подбора параметров, сохранить код воспроизведения и результат здесь. Стратегические гипотезы отделять от доказанных runtime/causal нарушений. Никакого утверждения о росте winrate, precision или доходности без независимых labels и holdout.

Прежние универсальные вопросы остаются: degree/anchors, ретест/две линии и lifecycle. Existing stale gate, coverage diagnostics и ACK safeguards не предлагать как отсутствующие новые функции.
