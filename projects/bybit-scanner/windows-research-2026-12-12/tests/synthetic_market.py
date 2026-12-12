"""Synthetic positive control from existing test_engine_release, not market data."""
from dataclasses import replace
from engine import Candle
STEP=420000
DAY=86400000

def prices_at(anchors, size):
    return [next(x + (y-x)*(i-a)/(b-a)
                 for (a, x), (b, y) in zip(anchors, anchors[1:]) if a <= i <= b)
            for i in range(size)]


def positive_history(direction="long", midnight=False, oscillator=False):
    anchors = [(0, 110), (8, 118), (20, 85), (30, 130), (45, 108),
               (60, 120), (70, 105), (80, 112), (84, 90), (90, 99),
               (104, 84.5), (107, 84.6)]
    bars = [Candle(i*STEP, p, p+.1, p-.1, p, 1)
            for i, p in enumerate(prices_at(anchors, 108))]
    bars[20] = Candle(20*STEP, 87, 87.1, 83.9, 87, 1)
    bars[104] = Candle(104*STEP, 84.5, 84.6, 84.0, 84.5, 1)
    if oscillator:
        for i in range(108, 114):
            p = 84.6 + (i-107)*.03
            bars.append(Candle(i*STEP, p, p+.1, p-.1, p, 1))
    if midnight:
        offset = (1428-80*7)*60000
        bars = [replace(c, t=c.t+offset+(300000 if i >= 81 else 0))
                for i, c in enumerate(bars)]
    if direction == "short":
        bars = [Candle(c.t, 200-c.o, 200-c.l, 200-c.h, 200-c.c, c.v) for c in bars]
    return bars


def complete_market(direction="long", midnight=False):
    source = positive_history()[:107]
    fine = [Candle(c.t+j*15000, c.c, c.h if j == 0 else c.c,
                   c.l if j == 0 else c.c, c.c, 1) for c in source for j in range(28)]
    local = [(0, 85), (20, 85.2), (26, 84.8), (32, 85.0), (38, 84.4),
             (46, 84.6), (52, 84.2), (58, 84.24), (59, 84.28)]
    fine = fine[:105*28] + [Candle(105*STEP+i*15000, p, p+.002, p-.002, p, 1)
                             for i, p in enumerate(prices_at(local, 60))]
    if midnight:
        offset = (1428-80*7)*60000
        fine = [replace(c, t=c.t+offset+(300000 if i >= 81*28 else 0))
                for i, c in enumerate(fine)]
    minute = []
    for i in range(0, len(fine)-3, 4):
        group = fine[i:i+4]
        minute.append(Candle(group[0].t, group[0].o, max(c.h for c in group),
                             min(c.l for c in group), group[-1].c, sum(c.v for c in group)))
    if midnight:
        p = next(c.c for c in minute if c.t == 1427*60000)
        minute += [Candle(i*60000, p, p, p, p, 4) for i in range(1435, 1440)]
        minute.sort(key=lambda c: c.t)
    if direction == "short":
        minute, fine = [[Candle(c.t, 200-c.o, 200-c.l, 200-c.h, 200-c.c, c.v)
                         for c in data] for data in (minute, fine)]
    return minute, fine

