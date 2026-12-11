# Igor Andreev — public-source verification notes

Checked 2026-12-11 for scanner signal-quality audit. Research thread `a_1ystd0w5fq4gsyv5pt1c`. Scope: exact user-supplied YouTube handle `@igor_kripta`; 10 targeted public web search/scrape calls, no browser, no account access. Supplement to existing audit, not a complete strategy specification.

## Delta versus existing repository audit

Compared with `AUTHOR-SOURCES-AUDIT-2026-12-11-RU.md` after research. That audit already has substantially stronger wave/MTF/divergence evidence from extracted transcripts of SUsMOHmj8Qc, fqloAOmIIVk, o5gn17JyHXo and prior partial video/ASR work. **This note does not replace it or imply those transcript extractions were unavailable.** New material here is the directly readable historical Telegram evidence for liquidity attraction/removal and stop caution, plus one additional first-party YouTube→Telegram cross-link and description. No new implementation-ready strategy rule was established. “Not verified” below means not verified in this narrow pass; consult existing audit for evidence already available on MTF examples and structural stops.

## Attribution verified

- Exact channel: https://www.youtube.com/@igor_kripta . Search index names Igor Andreev and describes wave analysis / gold / crypto. Channel-page scrape yielded some video metadata but also a 401 error.
- Stronger first-party cross-link: https://www.youtube.com/watch?v=gomoBuYw8UE — “ВОЛНЫ РАБОТАЮТ! МОИ ПРОГНОЗЫ ПО МОНЕТАМ И ИХ РЕАЛИЗАЦИЯ!”, published 2024-03-02, author Igor_Kripta, links back to exact handle. Its readable description says: “Мой Телеграм: https://t.me/igorcryptotrader (это мой единственный официальный канал!)”. Thus the public Telegram posts below have an attributable first-party linkage, rather than only a similar display name.

## Verifiable text evidence

These are quotations of readable descriptions/posts, **not** quotations of spoken video content. Dates are shown by scraped sources.

| Topic | Source and precise evidence | What it does / does not establish |
|---|---|---|
| Strategy identity | Video above, description: “по стратегии «Волновой анализ + индикаторы»”. Chapter 00:00–09:10: “Волны Эллиота что это? Как они работают. Структура волн. Моя стратегия заработка”. Chapter 1:27:51–1:38:59: “Мои индикаторы-помощники в торговле, робот”. | Verifies wave analysis + indicators as author's own framing. Does not reveal indicator formulas or a complete scanner rulebook. Timestamp link: https://www.youtube.com/watch?v=gomoBuYw8UE&t=5271s |
| Liquidity accumulation | https://t.me/igorcryptotrader/1572 (2024-02-13): “47500 поднакапливается ликвидность)” | Uses price-localized liquidity context; not a computable definition or entry trigger. |
| Liquidity removal | https://t.me/igorcryptotrader/1654 (2024-03-03): “Ликвидность сняли. Особо расти некуда ( Матик)” | Shows removal of liquidity considered in a market-specific forecast; does not specify sweep/reclaim mechanics, candle closure, or reversal confirmation. |
| Liquidity attraction | https://t.me/igorcryptotrader/1662 (2024-03-04): “Скопление ликвидности на 61300 по Биткоину, что может его привлечь внимание))” | Describes liquidity as a possible price destination; does not establish automatic reversal after reaching it. |
| Higher-timeframe context and stop risk | https://t.me/igorcryptotrader/1697 (2024-03-13): “На Биткоине дивергенция и причем на дневном графике.... просто аккуратнее)) Пока основная ликвидность находится на 50 000.” Also: “Просто оставаться в лонгах без стопа в надежде, что все равно отскочит, пока в данный момент не стоит)” | Verifies daily-chart divergence and stop-related caution in this specific forecast. Not evidence of exact MTF alignment, mandatory divergence gate, stop distance, risk %, or position sizing. |
| Fibonacci/contextual caution | https://t.me/igorcryptotrader/1571 (2024-02-13): “Ребят, если мы увидим еще один импульс вверх и плюс достигнем 227% по фибе, то с лонгами аккуратнее).” | Verifies contextual impulse/Fibonacci caution, not a universal 227% filter or a complete entry/exit model. |

## Explicit limits for the code audit

1. **No complete video transcript was retrieved in this pass.** The gomoBuYw8UE watch scrape returned description/chapters and the boilerplate “Follow along using the transcript”, but no spoken transcript. A 401 error appears alongside extracted metadata. Do not claim this video was watched or its oral instructions verified. Other video transcript extractions are documented in the existing audit above.
2. Search index surfaced a channel video title “Трейдинг на ликвидности: как мы забрали +1000$”, but did not return a watch URL or transcript. This is a discovery lead only; no performance claim or rule is adopted.
3. Not verified from the sources reviewed: exact MTF timeframes/alignment; false-breakout definition; close/reclaim/retest requirements; BOS/CHOCH/volume confirmations; maximum signal age; exact invalidation, stop, target, risk/reward, risk %, or sizing rules.
4. Therefore scanner quality improvements can be engineering/trading hypotheses to validate, but cannot be described as “Andreev's exact rules” without additional primary-source passages or user-provided lessons/transcripts.
5. Post examples are historical, edited in some cases, and context-specific. They are not a validated strategy or evidence of profitability. This sample cannot establish what the author does or does not teach elsewhere.

## Recovery / provenance

Public Telegram pages scraped: https://t.me/s/igorcryptotrader?before=1617 and https://t.me/s/igorcryptotrader?before=1691 . Scraper returned posts beyond the query boundary, so direct post links above, not query parameters, are the identifiers.

