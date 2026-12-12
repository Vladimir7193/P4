"""Experimental P3 annotation, independent of the unverified author-rule audit.

No trade levels or baseline eligibility are changed here. Only closed decision-
time data and previously confirmed 7m pivots may be consumed.
"""
import math

VERSION = 'p3-info-7m-line-v1'
LABELS = {'confirmed': 'P3 подтвержден',
          'not_confirmed': 'P3 не подтвержден',
          'insufficient_data': 'недостаточно данных'}
ASSUMPTIONS = [
    'Опоры: вершины волн 2 и 4 базовой пятиволновки 7м.',
    'Линейная шкала; UTC elapsed; проекция на время открытия свечи 15с.',
    'Подтверждение: закрытие последней 15с строго за линией после подтверждения волн.',
    'Это состояние за линией, не обязательно свежий пробой на последней свече.',
    'SHORT — экспериментальное зеркальное расширение, не подтвержденное правило автора.',
    'Базовые вход, стоп, цель не изменяются; авторские опоры и отступ стопа не установлены.',
]


def unavailable(reason='В старом снимке оценка P3 отсутствует; задним числом не восстановлена.'):
    return _result('insufficient_data', reason)


def _result(status, reason, **details):
    return {'version': VERSION, 'status': status, 'label': LABELS[status],
            'reason': reason, 'basis': 'experimental',
            'author_rule_verified': False,
            'author_status': 'insufficient_data',
            'author_reason': 'Точные авторские опоры, шкала, правило пробоя и стопа не установлены.',
            'assumptions': list(ASSUMPTIONS), **details}


def assess_p3(signal, setup, candles):
    """Annotate a frozen baseline candidate. Never authorize an author strategy."""
    def finite(x):
        return type(x) in (int, float) and math.isfinite(x)
    try:
        direction = signal['direction']
        points = setup['points']
        if direction not in ('long', 'short') or len(points) != 6:
            return unavailable('Нет полной базовой пятиволновки 7м.')
        decision, bar_time = signal['time'], signal['bar_time']
        if (not finite(decision) or not finite(bar_time) or decision != bar_time + 15000
                or not finite(setup['confirmed_at']) or setup['confirmed_at'] >= decision):
            return unavailable('Некорректное время решения или волны ещё не были доступны.')
        if any(not finite(p[k]) for p in points for k in ('t', 'p', 'confirmed_at')):
            return unavailable('Неполные значения пивотов 7м.')
        if (any(a['t'] >= b['t'] for a, b in zip(points, points[1:]))
                or any(p['confirmed_at'] < p['t'] or p['confirmed_at'] + 420000 > decision
                       for p in points)):
            return unavailable('Пивоты не упорядочены или используют будущее подтверждение.')
        expected = 'HLHLHL' if direction == 'long' else 'LHLHLH'
        if ''.join(p['kind'] for p in points) != expected:
            return unavailable('Направление и типы пивотов не согласованы.')
        if not candles or candles[-1].t != bar_time or not finite(candles[-1].c):
            return unavailable('Нет закрытой свечи решения 15с.')
        a, b = points[2], points[4]
        slope = (b['p'] - a['p']) / (b['t'] - a['t'])
        sign = 1 if direction == 'long' else -1
        line = a['p'] + slope * (bar_time - a['t'])
        if not finite(line) or line <= 0:
            return unavailable('Проекция линии вышла из допустимого диапазона цены.')
        if sign * slope >= 0:
            return _result('not_confirmed', 'Наклон линии 7м не направлен против ожидаемого входа.',
                           decision_at=decision)
        confirmed = sign * (candles[-1].c - line) > 0
        return _result('confirmed' if confirmed else 'not_confirmed',
                       ('Закрытие 15с строго за экспериментальной линией волн 2–4 на 7м.'
                        if confirmed else 'Закрытие 15с не вышло строго за линию волн 2–4 на 7м; касание не считается.'),
                       decision_at=decision, close=candles[-1].c, line_price=line,
                       anchors=[dict(a), dict(b)], direction=direction)
    except (KeyError, TypeError, IndexError, ValueError, OverflowError):
        return unavailable('Для оценки P3 не хватает корректных данных решения.')


def delivery_allowed(assessment, strict=False):
    return not strict or (isinstance(assessment, dict) and assessment.get('status') == 'confirmed')
