# Независимая causal-проверка — evidence checkpoint

2026-12-12. Проверен documentation HEAD `8429fe0e0668ebb1186bb0d5dadfae2e4724db9a`, code/tests HEAD `135d85084ebb8bf0fc608c843e22f22a0bad109a`.
Remote перед публикацией этого checkpoint совпал с 8429fe0; новый каталог отсутствовал. Runtime/старые доказательства не изменяются.

- Получены 68 файлов через GitHub connection; каждый пересчитан как Git blob и совпал с SHA pinned tree. Published candidate evidence hashes сверены с fetched bytes, все совпали. Baseline HTML SHA256 `6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e`.
- Rerun в отдельной копии: G1 7/7 exit0, G2 6/6 exit0. Historical probe оставлен без изменений: 5 PASS / 1 FAIL, exit1, sole FAIL full-OHLC attempt-source oracle несовместим с causal {o,t}. Старые embedded head/limits в его stdout — исторические метки, не текущий verdict.
- Собственный новый probe: 11 групп, 1072 assertions, causal behavior PASS; другой аналитический native waveform и каждый из 105 prefixes в 4 lifecycle случаях. Это не счёт независимых рыночных наблюдений.
- **F1 OPEN**: H0 invalid_plan на signal close имеет корректный source/no-attempt, но entry* отсутствуют вместо обещанного в CAUSAL-CONTRACT null на every unfilled. Строгий literal contract не полностью принят. См. F1-NULLABILITY.json. Код не исправлен; требуется новое OK на узкий план или явное уточнение optional semantics.

Промежуточный итог: causal decision/identity/provenance поведение подтверждено синтетически; G2 PARTIAL / STOP, G3 NOT RUN. Итоговая матрица/заключение будут отдельной записью после проверки опубликованного evidence commit. Никаких HTML/UI/live/ордеров/видео/рыночных данных/MAE-MFE/uncertainty изменений.

Повтор собственного probe из root checkout: `node signal-quality-review/trendline-v01/independent-causal-2026-12-12/independent-causal-probes.cjs "$PWD"`. G1/G2 runners перезаписывают root evidence, поэтому запускать их только в disposable copy и сохранять stdout отдельно.
