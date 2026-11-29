"""Finite P2 outline families and whole-constituent constraints.

Outlines are hypotheses, never proof of their internals or parent position.
Exact barrier equality is a bounded subset, not a numerical market tolerance.
"""
from itertools import product

COMBINATIONS = ("double_three", "triple_three")
TRIANGLES = ("triangle", "barrier_triangle", "expanding_triangle")


def normalized(points):
    sign = 1 if points[0]['kind'] == 'L' else -1
    return [sign*p['p'] for p in points]


def combination_shapes(points):
    if len(points) not in (4, 6):
        return []
    q = normalized(points)
    if q[-1] <= q[0] or any((b-a)*(1 if j % 2 == 0 else -1) <= 0
                            for j, (a, b) in enumerate(zip(q, q[1:]))):
        return []
    name = COMBINATIONS[0 if len(points) == 4 else 1]
    # Counts depend on constituent type; no one fixed 333 macro scheme.
    return [(name, 'Double three W-X-Y' if len(points) == 4 else
             'Triple three W-X-Y-X-Z', (), False)]


def triangle_shapes(points):
    if len(points) != 6:
        return []
    q = normalized(points)
    if q[-1] <= q[0] or any((b-a)*(1 if j % 2 == 0 else -1) <= 0
           for j, (a, b) in enumerate(zip(q, q[1:]))):
        return []
    if q[2] < q[4] < q[5] < q[3] < q[1]:
        ratio = (q[5]-q[4])/(q[1]-q[0])
        if .15 <= ratio <= .90:
            return [('triangle', 'ABCDE contracting/running triangle', (3,)*5, False)]
    if ((q[1] == q[3] and q[2] < q[4] < q[5] < q[3]) or
            (q[2] == q[4] and q[4] < q[5] < q[3] < q[1])):
        return [('barrier_triangle', 'ABCDE exact barrier triangle', (3,)*5, False)]
    lengths = [abs(b-a) for a, b in zip(q, q[1:])]
    if (q[4] < q[2] < q[0] and q[1] < q[3] < q[5]
            and all(a < b for a, b in zip(lengths, lengths[1:]))):
        return [('expanding_triangle', 'ABCDE expanding triangle', (3,)*5, False)]
    return []


def constituent_assignment(kind, legs):
    """Return one viable whole assignment, not independent permissive unions.

    Unknown legs keep a constraint unresolved. Search is bounded by 128
    assignments; truncation never means proven failure.
    """
    if kind not in COMBINATIONS + TRIANGLES:
        return None
    expected = 3 if kind == 'double_three' else 5
    if len(legs) != expected:
        return {'status': 'unresolved', 'reason': 'constituent_detail_unresolved'}
    if any(leg['status'] == 'not_supported' for leg in legs):
        return {'status': 'not_supported', 'reason': 'constituent_model_missing'}
    if any(leg['status'] == 'unresolved' for leg in legs):
        return {'status': 'unresolved', 'reason': 'constituent_detail_unresolved'}
    options = [list(dict.fromkeys(m['type'] for m in leg['models']
                                 if m['status'] != 'not_supported'))
               for leg in legs]
    if any(not choices for choices in options):
        return {'status': 'not_supported', 'reason': 'constituent_model_missing'}
    for count, selection in enumerate(product(*options)):
        if count >= 128:
            return {'status': 'unresolved', 'reason': 'constituent_assignment_budget'}
        if kind in COMBINATIONS:
            components = selection[::2]
            corrective = ('zigzag', 'flat', 'expanded_flat', 'running_flat',
                          'double_zigzag', 'triple_zigzag') + COMBINATIONS + TRIANGLES
            # A double/triple zigzag is a separate family, not a combination
            # of repeated zigzags masquerading as a sideways double three.
            valid = (all(x in ('zigzag', 'flat', 'expanded_flat', 'running_flat') + TRIANGLES
                         for x in components)
                     and components.count('zigzag') <= 1
                     and sum(x in TRIANGLES for x in components) <= 1
                     and all(x not in TRIANGLES for x in components[:-1])
                     and all(x in corrective for x in selection[1::2])
                     and all(x not in TRIANGLES for x in selection[1:-2:2]))
        else:
            # Four simple zigzags plus at most one complex zigzag or E triangle.
            valid = (all(x in ('zigzag', 'double_zigzag', 'triple_zigzag') + TRIANGLES
                         for x in selection)
                     and sum(x != 'zigzag' for x in selection) <= 1
                     and all(x not in TRIANGLES for x in selection[:-1]))
        if valid:
            return {'status': 'supported_partial', 'selected_types': list(selection),
                    'fully_validated': False}
    return {'status': 'not_supported', 'reason': 'whole_constituent_constraint'}


def diagonal_boundary(points):
    """Measured endpoint vs line13; not a predicted breakout or reversal."""
    if len(points) != 6:
        return None
    q = normalized(points)
    t = [p['i'] for p in points]
    if len(points) != 6 or t[3] <= t[1]:
        return None
    line = q[1]+(q[3]-q[1])*(t[5]-t[1])/(t[3]-t[1])
    delta = q[5]-line
    return {'endpoint_vs_line13': 'beyond' if delta > 0 else 'touch' if delta == 0 else 'short_of',
            'normalized_distance': delta, 'formula': 'Q5 - (Q1 + (Q3-Q1)*(I5-I1)/(I3-I1))',
            'source_indices': [1, 3, 5], 'not_reversal_confirmation': True,
            'truncated_fifth': q[5] <= q[3],
            'fifth_vs_third': 'beyond' if q[5] > q[3] else 'equal' if q[5] == q[3] else 'short_of',
            'throwover_confirmation': False}
