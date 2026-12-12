# Продолжение после независимого causal-ревью

- Reviewed code/tests HEAD: `135d85084ebb8bf0fc608c843e22f22a0bad109a`.
- Reviewed initial docs HEAD: `8429fe0e0668ebb1186bb0d5dadfae2e4724db9a`.
- Independent probes/evidence commit: `871cbb21fff3965c8af572c6b3a2a7707fcf6af8`; remote HEAD повторно совпал, 11 файлов повторно fetched и byte-identical.
- Final docs HEAD: commit, добавляющий этот файл; получить через GitHub, не подставлять self-SHA.

## Read order

1. INDEPENDENT-REVIEW-RU.md — независимый verdict и F1.
2. T13-T20-MATRIX-RU.md — точные residual blockers.
3. INDEPENDENT-PROBES.json + source probe; G1/G2 evidence/stdout; HISTORICAL-stdout.txt; VERIFIED-SNAPSHOT/PUBLISHED-HASH-ASSOCIATION/POST-PUBLICATION-VERIFICATION.
4. Предыдущие SAVE-STOP-FINAL-RU.md, CAUSAL-CONTRACT.md, narrow provenance authorization и original protocol/plan при необходимости.

**Causal behavior PASS; literal full contract PARTIAL (F1 nullability). G1 technical PASS; G2 PARTIAL / STOP; G3 NOT RUN.** Runtime не исправлялся. Новые independent probes/evidence/docs разрешены; любые исправления найденных дефектов требуют нового OK. Ни HTML, ни market fetch/observation/live/Entry/Telegram/ордера, ни методика MAE/MFE/uncertainty в эту сессию не входили.

До любой записи сверить remote HEAD/diff и target files; не перетирать внешние изменения. Старые evidence сохранять, runners запускать в disposable checkout: они перезаписывают root G1/G2 output. Повтор собственного теста из checkout root: `node signal-quality-review/trendline-v01/independent-causal-2026-12-12/independent-causal-probes.cjs "$PWD"`.

F1: H0 invalid_plan emitted at signal close, no attempt/fill — верно; entry*/attempt* sparse, не explicit null. Это pre-existing shape, не показанная ошибка PnL. План и eventId/backcompat risk описаны в отчёте, изменений нет.

T19 остаётся ограничение native pre-horizontal rejection coverage; T20 methods/frozen market protocol отсутствуют. Не превращать synthetic green в полный G2/качество стратегии. Для продолжения запрашивать конкретный узкий этап, budget/reserve и authorization, а не считать прошлое одобрение разрешением на всё.
