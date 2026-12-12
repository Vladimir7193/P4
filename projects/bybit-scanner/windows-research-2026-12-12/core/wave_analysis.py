"""Bounded, closed-bar wave *research*, NOT Igor's method or a trading signal.

``analyze(candles, step, anchor=None)`` accepts engine.Candle-compatible objects;
timestamps and step are integer milliseconds. ALL supplied candles must already
be closed (Candle has no live/closed flag). No clock-based guess is made. An
explicit ``closed=False``/``is_closed=False`` is rejected. At most the last 500
bars are replayed, in input order, without mutating them. Invalid inputs raise
ValueError. Prices must be finite with absolute value <= 1e100.

Research thresholds, not Elliott doctrine: strict unique pivots at wings
1/2/4/8; simultaneous high/low pivots ignored. Zigzag B/A < .90, C/A in
[.50, 2.618]; flat B/A in [.90, 1.05], C/A in [.80, 1.618]; expanded/running
flat B/A in (1.05, 1.618], C/A in [.50, 2.618]. A running flat C ends strictly
between the origin and A, an expanded flat beyond A. Triangle boundaries
contract, final/initial width in [.15, .90]. Diagonal/wedge requires advancing
boundaries, wave-1/4 overlap, and >=5% width change. Flag has a pole followed
by a countertrend channel: retracement [.10, .80], relative slope mismatch
<= .50. Wedges/flags are GEOMETRY ONLY, never verified Elliott diagonals.

Counts 5-3-5, 3-3-5, 3-3-3-3-3 and 5-3-5-3-5 are measured using the next
smaller wing's alternating pivots, including exact parent endpoints, all
confirmed by the candidate's publication close. ``count_verified`` means ONLY
the observed leg count agrees, not full recursive Elliott validation. These
counts are diagnostic only. There is no 'two zigzags' ban.
An additional bounded model_tree now checks supported internal models, not
only counts. candidate requires all direct legs to have supported models with
no known unsupported descendants in this sampled tree. Leaves at wing 1,
missing exact endpoints and unsupported combinations remain unresolved;
this is not complete Elliott validation or a verified higher-degree context.
Progressing double/triple zigzags W-X-Y(/X-Z) are published only when each
constituent resolves to a supported model; their W/Y/Z must be zigzags and X
corrective. A single measured swing is unresolved internal resolution, not a
failed model. Bounded double/triple threes check whole constituent assignments,
not a universal quantitative definition of sideways price movement.
Wave 3 must not be strictly shorter than BOTH 1 and 5; wave 4 cannot overlap
wave 1 in an impulse. No upper limit is imposed on wave 5.
Contracting overlapping ending diagonals additionally require five supported
zigzags. Only terminal impulse-5/ABC-C positions are supported inside a parent;
nonterminal complex-correction branches cannot hide an ending diagonal. Root
ending outlines have unknown parent position and never become candidate.
Leading diagonals support strict contracting OR expanding overlapping
33333 (zigzags) and 53535 (impulse/zigzag/impulse/zigzag/impulse) subsets,
but only impulse-1/zigzag-A parent positions. Expanding
requires growing actionary/reactionary legs and diverging 1-3 / 2-4 lines;
all origins and ends must advance. These are bounded research subsets, not
universal definitions. The source describes 5-3-5-3-5 as an alternative with
an unsettled strict definition; it is labelled accordingly, not as doctrine.
Mixed subdivisions are excluded. Expanding endings use the same strict expanding
outline with five zigzags and an explicit disputed-source research convention.
Contracting truncated/equal fifths retain unresolved truncation-extent qualification;
no numerical definition of 'slimmest margins' or reversal is invented. A root
leading outline has unknown position and likewise never becomes candidate.

Replay publishes a new immutable ID on each new pivot configuration, including
same-side extreme replacements; it never rewrites its points/confirmation.
Candidate origin is a deliberately conservative *continuation hypothesis*
invalidation level: a subsequent wick strictly through it irreversibly cancels
that hypothesis, NOT the existence of a completed historical price shape.
Time gaps disconnect still-live hypotheses/zones, never stitch their pivots.
Only continuous_step's UTC-day 7m short-tail exception is accepted. A price
sweep is a first wick penetration of an untouched, previously CONFIRMED pivot
followed by a close back inside: a price proxy, not order-flow evidence.
FVG = strict three-bar wick non-overlap; price_gap = adjacent-bar wick
non-overlap, independently reported. Later wicks measure irreversible directional
price reach, NOT traded volume or proof every price traded. A jump through a
zone can reach its far boundary without an observed candle-range intersection.
Zone publication definitions freeze their source OHLC bars; author balance and
actual order/stop/liquidation evidence remain explicitly unavailable from OHLC.

The last 60 publications, 180 levels and 50 zones are retained; older records
may be evicted. Preservation is within this 500-bar replay, not persistent
storage across rolling windows. Runtime is bounded by 500 bars/four scales;
no network, future candles, randomness, dependencies or wall-clock access.
"""

import math
from divergence import continuous_step
from wave_context import enrich_analysis
from wave_grammar import (COMBINATIONS, TRIANGLES, combination_shapes,
                          triangle_shapes, constituent_assignment, diagonal_boundary)


WINGS = (1, 2, 4, 8)
MAX_BARS, MAX_PATTERNS, MAX_LEVELS, MAX_ZONES = 500, 60, 180, 50
_LIVE = ("candidate", "structural_only")
_DISCLAIMER = "Research only; not Igor's method, not a trading signal."
_COUNT_WARNING = "count_verified is a lower-scale swing count, not full Elliott validation."
MAX_TREE_NODES = 128
_SIMPLE_CORRECTIONS = ("zigzag", "flat", "expanded_flat", "running_flat")
_COMPLEX_TYPES = ("double_zigzag", "triple_zigzag") + COMBINATIONS
_CORRECTIONS = _SIMPLE_CORRECTIONS + _COMPLEX_TYPES
_LEADING_SUBDIVISIONS = ("3-3-3-3-3", "5-3-5-3-5")


def _close(bar, step):
    return bar.t + step


def _validate(candles, step, anchor):
    if type(step) is not int or step <= 0:
        raise ValueError("step must be a positive integer in milliseconds")
    if anchor not in (None, "epoch", "utc_day"):
        raise ValueError("anchor must be None, epoch or utc_day")
    try:
        total = len(candles)
        data = list(candles[-MAX_BARS:])
    except (TypeError, AttributeError, KeyError) as exc:
        raise ValueError("candles must be a sliceable sequence of closed Candle objects") from exc
    previous = None
    for bar in data:
        try:
            if type(bar.t) is not int:
                raise ValueError("candle timestamps must be integer milliseconds")
            if previous is not None and bar.t <= previous:
                raise ValueError("candle timestamps must be strictly increasing")
            if (getattr(bar, "closed", True) is False
                    or getattr(bar, "is_closed", True) is False):
                raise ValueError("only closed candles are accepted")
            values = (bar.o, bar.h, bar.l, bar.c)
            if any(isinstance(x, bool) or not isinstance(x, (int, float))
                   or not math.isfinite(x) or abs(x) > 1e100 for x in values):
                raise ValueError("OHLC must be finite numbers with absolute value <= 1e100")
            if not bar.l <= min(bar.o, bar.c) <= max(bar.o, bar.c) <= bar.h:
                raise ValueError("inconsistent OHLC bounds")
            previous = bar.t
        except AttributeError as exc:
            raise ValueError("candles must expose t/o/h/l/c attributes") from exc
    return data, total


def _pivot(data, i, wing, confirmed, segment):
    center = data[i]
    neighbors = data[i-wing:i] + data[i+1:i+wing+1]
    high = all(center.h > x.h for x in neighbors)
    low = all(center.l < x.l for x in neighbors)
    if high == low:
        return None
    return {"i": i, "t": center.t, "p": center.h if high else center.l,
            "kind": "H" if high else "L", "confirmed_at": confirmed,
            "segment": segment}


def _append(chain, point):
    if chain and chain[-1]["kind"] == point["kind"]:
        old = chain[-1]
        if ((point["kind"] == "H" and point["p"] > old["p"])
                or (point["kind"] == "L" and point["p"] < old["p"])):
            chain[-1] = point
            return True
        return False
    chain.append(point)
    return True


def _shapes(points):
    """Return external-shape hypotheses only; no internal count is inferred."""
    sign = 1 if points[0]["kind"] == "L" else -1
    q = [sign * p["p"] for p in points]
    if len(points) == 4:
        a, b, c = q[1]-q[0], q[1]-q[2], q[3]-q[2]
        if min(a, b, c) <= 0:
            return []
        rb, rc = b/a, c/a
        if 0 < rb < .90 and .50 <= rc <= 2.618 and q[3] > q[1]:
            return [("zigzag", "ABC zigzag", (5, 3, 5), False)]
        if .90 <= rb <= 1.05 and .80 <= rc <= 1.618 and q[3] >= q[1]:
            return [("flat", "ABC flat", (3, 3, 5), False)]
        if 1.05 < rb <= 1.618 and .50 <= rc <= 2.618:
            if q[3] > q[1]:
                return [("expanded_flat", "ABC expanded flat", (3, 3, 5), False)]
            if q[0] < q[3] < q[1]:
                return [("running_flat", "ABC running flat", (3, 3, 5), False)]
        return []
    if len(points) != 6:
        return []
    out = []
    w1, w3, w5 = q[1]-q[0], q[3]-q[2], q[5]-q[4]
    advancing = q[0] < q[2] < q[4] and q[1] < q[3] < q[5]
    if (advancing and q[2] < q[1] and q[4] < q[3]
            and q[4] > q[1] and min(w1, w3, w5) > 0
            and w3 >= min(w1, w5)):
        out.append(("impulse", "1-2-3-4-5 impulse", (5, 3, 5, 3, 5), False))
    initial, final = q[1]-q[0], q[5]-q[4]
    out.extend(triangle_shapes(points))
    if (advancing and q[2] < q[1] and q[4] < q[1]
            and initial > 0 and final > 0
            and abs(final/initial-1) >= .05):
        out.append(("diagonal", "Diagonal / wedge (geometry only)", (), True))
    # Pole p0->p1, then a descending channel through p1..p5.
    pole = q[1]-q[0]
    if pole > 0 and q[1] > q[3] > q[5] > q[4] and q[2] > q[4]:
        high_slope = (q[5]-q[1])/(points[5]["i"]-points[1]["i"])
        low_slope = (q[4]-q[2])/(points[4]["i"]-points[2]["i"])
        mismatch = abs(high_slope-low_slope)/max(abs(high_slope), abs(low_slope))
        retrace = (q[1]-q[4])/pole
        if .10 <= retrace <= .80 and mismatch <= .50:
            out.append(("flag", "Countertrend flag (geometry only)", (), True))
    return out


def _contracting_diagonal_outline(points, allow_truncation=False):
    """Shared strict contracting, overlapping OUTLINE, not a wave-type proof.

    Supported subset: advancing ends, shrinking actionary/reactionary legs,
    converging 1-3 / 2-4 lines with positive width through point 5. Ending
    research may retain truncated fifths with unresolved extent qualification.
    Actual zigzag constituents and the parent's position are separate.
    """
    if len(points) != 6:
        return []
    sign = 1 if points[0]["kind"] == "L" else -1
    q = [sign*x["p"] for x in points]
    t = [x["i"] for x in points]
    if not all(a < b for a,b in zip(t,t[1:])):
        return []
    if not (q[0] < q[2] < q[4] < q[1] < q[3] and q[5] > q[4]):
        return []
    if not allow_truncation and not q[5] > q[3]:
        return []
    w1,w3,w5 = q[1]-q[0],q[3]-q[2],q[5]-q[4]
    if not (w1 > w3 > w5 > 0 and q[1]-q[2] > q[3]-q[4] > 0):
        return []
    upper = (q[3]-q[1])/(t[3]-t[1])
    lower = (q[4]-q[2])/(t[4]-t[2])
    width_start = q[1]-(q[2]+lower*(t[1]-t[2]))
    width_end = q[1]+upper*(t[5]-t[1])-(q[2]+lower*(t[5]-t[2]))
    if not (upper < lower and 0 < width_end < width_start):
        return []
    return True


def _ending_shapes(points):
    form = ("contracting" if _contracting_diagonal_outline(points, True) else
            "expanding" if _expanding_diagonal_outline(points) else None)
    if form is None:
        return []
    return [("ending_diagonal", f"{form.capitalize()} ending diagonal (partial research)",
             (3,3,3,3,3), False)]


def _leading_shapes(points):
    """Outline only; default count is diagnostic, internals choose the scheme."""
    form = _leading_diagonal_form(points)
    if form is None:
        return []
    return [("leading_diagonal", f"{form.capitalize()} leading diagonal (partial research)",
             (3,3,3,3,3), False)]


def _expanding_diagonal_outline(points):
    """Strict advancing, overlapping expanding OUTLINE, not wave proof.

    Growing 1<3<5 and 2<4 are conservative subset restrictions; divergence
    alone is insufficient. Lines 1-3 / 2-4 must have positive, increasing
    width from P1 through P5. Truncation, nonadvancing origins and equal-leg
    boundaries are excluded, not asserted invalid in every Elliott taxonomy.
    Ending use additionally carries a disputed-source research qualification.
    """
    if len(points) != 6:
        return False
    sign = 1 if points[0]["kind"] == "L" else -1
    q = [sign*x["p"] for x in points]
    t = [x["i"] for x in points]
    if not all(a < b for a, b in zip(t, t[1:])):
        return False
    if not (q[0] < q[2] < q[4] < q[1] < q[3] < q[5]):
        return False
    w1, w3, w5 = q[1]-q[0], q[3]-q[2], q[5]-q[4]
    if not (0 < w1 < w3 < w5 and 0 < q[1]-q[2] < q[3]-q[4]):
        return False
    upper = (q[3]-q[1])/(t[3]-t[1])
    lower = (q[4]-q[2])/(t[4]-t[2])
    width_start = q[1]-(q[2]+lower*(t[1]-t[2]))
    width_end = q[1]+upper*(t[5]-t[1])-(q[2]+lower*(t[5]-t[2]))
    return upper > lower and 0 < width_start < width_end


def _leading_diagonal_form(points):
    if _contracting_diagonal_outline(points):
        return "contracting"
    if _expanding_diagonal_outline(points):
        return "expanding"
    return None


def _leading_position(parent_type, leg_index):
    return parent_type in ("impulse", "zigzag") and leg_index == 0


def _ending_position(parent_type, leg_index):
    return ((parent_type == "impulse" and leg_index == 4) or
            (parent_type in _SIMPLE_CORRECTIONS and leg_index == 2))


def _complex_shapes(points):
    """Conservative progressing double/triple zigzag outlines, not evidence.

    W/Y(/Z) must later resolve to whole zigzag models. X is corrective.
    Progressing origins and endpoints and <100% X retracements define the
    supported subset; sideways combinations are deliberately not called this.
    No Fibonacci cutoffs are inferred from the video.
    """
    if len(points) not in (4, 6):
        return []
    sign = 1 if points[0]["kind"] == "L" else -1
    q = [sign*p["p"] for p in points]
    if any((q[j+1]-q[j]) * (1 if j % 2 == 0 else -1) <= 0
           for j in range(len(q)-1)):
        return []
    origins, ends = q[::2], q[1::2]
    if not (all(a < b for a, b in zip(origins, origins[1:])) and
            all(a < b for a, b in zip(ends, ends[1:]))):
        return []
    if len(points) == 4:
        return [("double_zigzag", "Double zigzag W-X-Y", (3, 3, 3), False)]
    return [("triple_zigzag", "Triple zigzag W-X-Y-X-Z", (3, 3, 3, 3, 3), False)]


def _point_labels(kind, size):
    if kind in ("double_zigzag", "double_three"):
        return ("0", "W", "X", "Y")
    if kind in ("triple_zigzag", "triple_three"):
        return ("0", "W", "X1", "Y", "X2", "Z")
    return tuple("0ABC" if size == 4 else "0ABCDE" if kind in TRIANGLES else "012345")


def _subwaves(points, lower_events, expected, confirmed):
    """Local replay avoids a later same-kind replacement erasing an endpoint."""
    legs = []
    for j, (a, b) in enumerate(zip(points, points[1:])):
        local = []
        for p in lower_events:
            if a["i"] <= p["i"] <= b["i"] and p["confirmed_at"] <= confirmed:
                _append(local, p)
        endpoints = (len(local) >= 2 and local[0]["i"] == a["i"]
                     and local[-1]["i"] == b["i"]
                     and local[0]["kind"] == a["kind"]
                     and local[-1]["kind"] == b["kind"]
                     and local[0]["p"] == a["p"] and local[-1]["p"] == b["p"])
        count = len(local)-1 if endpoints else None
        target = expected[j] if expected else None
        legs.append({"from_t": a["t"], "to_t": b["t"], "expected_count": target,
                     "observed_count": count, "endpoints_measured": bool(endpoints),
                     "count_verified": target is not None and count == target,
                     "points": [{"t": p["t"], "p": p["p"],
                                 "label": str(k), "confirmed_at": p["confirmed_at"]}
                                for k, p in enumerate(local)]})
    return legs


def _internal_types(parent_type, leg_index, subdivision=None):
    """Conservative supported grammar, not an exhaustive Elliott taxonomy.

    Leading supports whole 33333 or 53535 schemes, not arbitrary mixtures. Triangle
    is permitted in impulse 4 and zigzag B, not impulse 2 or a motive leg.
    Double/triple zigzags are allowed only with supported constituent models.
    """
    if parent_type == "impulse":
        return (("impulse", "leading_diagonal") if leg_index == 0 else
                ("impulse", "ending_diagonal") if leg_index == 4 else
                ("impulse",)) if leg_index in (0, 2, 4) else (
            _CORRECTIONS + (TRIANGLES if leg_index == 3 else ()))
    if parent_type == "zigzag":
        return (_CORRECTIONS + TRIANGLES if leg_index == 1 else
                ("impulse", "ending_diagonal") if leg_index == 2 else
                ("impulse", "leading_diagonal"))
    if parent_type in ("flat", "expanded_flat", "running_flat"):
        return (("impulse", "ending_diagonal") if leg_index == 2 else
                _CORRECTIONS + (TRIANGLES if leg_index == 1 else ()))
    if parent_type == "leading_diagonal" and subdivision == "5-3-5-3-5":
        return ("impulse",) if leg_index % 2 == 0 else ("zigzag",)
    if parent_type in ("ending_diagonal", "leading_diagonal"):
        return ("zigzag",)
    if parent_type in TRIANGLES:
        return ("zigzag", "double_zigzag", "triple_zigzag") + (TRIANGLES if leg_index == 4 else ())
    if parent_type in COMBINATIONS:
        if leg_index % 2:
            final_x = 1 if parent_type == 'double_three' else 3
            return _CORRECTIONS + (TRIANGLES if leg_index == final_x else ())
        last = 2 if parent_type == "double_three" else 4
        return _SIMPLE_CORRECTIONS + (TRIANGLES if leg_index == last else ())
    if parent_type in _COMPLEX_TYPES:
        final_x = 1 if parent_type == 'double_zigzag' else 3
        return (("zigzag",) if leg_index % 2 == 0 else
                _CORRECTIONS + (TRIANGLES if leg_index == final_x else ()))
    return ()


def _internal_chain(a, b, events, confirmed, segment):
    """Replay only the publication's own segment and information cutoff."""
    chain = []
    for p in events:
        if (p.get("segment", segment) == segment and
                a["i"] <= p["i"] <= b["i"] and p["confirmed_at"] <= confirmed):
            _append(chain, p)
    endpoints = (len(chain) >= 2 and
                 all(chain[0][key] == a[key] and chain[-1][key] == b[key]
                     for key in ("i", "t", "p", "kind")))
    return chain, endpoints


def _model_tree(kind, points, wing, events, confirmed, segment, budget=None,
                parent_type=None, parent_leg_index=None, terminal_scope=True,
                leading_subdivision=None):
    """A bounded tree of *sampled* internal hypotheses, frozen at publication.

    partial: supported outer geometry, descendants unresolved;
    not_supported: at least one measured leg has no supported viable model;
    unresolved: no finer scale, endpoint coverage, or implementation.
    None of these statuses constitutes complete Elliott validation. In
    particular, no matching sampled model does NOT disprove other pivot
    selections, a diagonal, an extension or a complex correction.
    """
    if budget is None:
        budget = [MAX_TREE_NODES]
    budget[0] -= 1
    node = {"type": kind, "degree": f"wing_{wing}",
            "direction": "up" if points[-1]["p"] > points[0]["p"] else "down",
            "from_t": points[0]["t"], "to_t": points[-1]["t"],
            "confirmed_at": confirmed, "segment_id": segment,
            "status": "unresolved", "fully_validated": False, "legs": []}
    if kind == "ending_diagonal":
        allowed_position = _ending_position(parent_type, parent_leg_index) and terminal_scope
        node["parent_context"] = {"parent_type": parent_type,
                                  "leg_index": parent_leg_index,
                                  "position_supported": allowed_position,
                                  "terminal_ancestor_scope": terminal_scope,
                                  "higher_context_fully_validated": False}
        if parent_type is not None and not allowed_position:
            node["status"], node["reason"] = "not_supported", "ending_position_not_allowed"
            return node
        if not _ending_shapes(points):
            node["status"], node["reason"] = "not_supported", "ending_outline_not_supported"
            return node
        node["diagonal_form"] = ("expanding" if _expanding_diagonal_outline(points) else "contracting")
        node["diagonal_boundary"] = diagonal_boundary(points)
        node["source_convention"] = ("expanding_ending_disputed_research_only"
                                     if node["diagonal_form"] == "expanding" else
                                     "truncation_extent_unspecified_research_only"
                                     if node["diagonal_boundary"]["truncated_fifth"] else
                                     "source_described_contracting_subset")
        node['qualification_status'] = ('unresolved' if node['diagonal_boundary']['truncated_fifth']
                                        else 'bounded_research_subset')
        if node['diagonal_boundary']['truncated_fifth']:
            node['qualification_reason'] = 'source_truncation_slimness_has_no_numeric_limit'
    if kind in TRIANGLES:
        allowed_position = ((parent_type == 'impulse' and parent_leg_index == 3) or
                            (parent_type in _SIMPLE_CORRECTIONS and parent_leg_index == 1) or
                            (parent_type in TRIANGLES and parent_leg_index == 4) or
                            (parent_type in _COMPLEX_TYPES and
                             (parent_leg_index == (1 if parent_type in ('double_three', 'double_zigzag') else 3)
                              or (parent_type in COMBINATIONS and parent_leg_index ==
                                  (2 if parent_type == 'double_three' else 4)))))
        node['parent_context'] = {'parent_type': parent_type, 'leg_index': parent_leg_index,
                                  'position_supported': allowed_position,
                                  'higher_context_fully_validated': False}
        if parent_type is not None and not allowed_position:
            node['status'], node['reason'] = 'not_supported', 'triangle_position_not_allowed'
            return node
    if kind == "leading_diagonal":
        allowed_position = _leading_position(parent_type, parent_leg_index)
        node["parent_context"] = {"parent_type": parent_type,
                                  "leg_index": parent_leg_index,
                                  "position_supported": allowed_position,
                                  "higher_context_fully_validated": False}
        if parent_type is not None and not allowed_position:
            node["status"], node["reason"] = "not_supported", "leading_position_not_allowed"
            return node
        if not _leading_shapes(points):
            node["status"], node["reason"] = "not_supported", "leading_outline_not_supported"
            return node
        node["diagonal_form"] = _leading_diagonal_form(points)
        if leading_subdivision is None:
            # Compare WHOLE schemes. A permissive per-leg union would accept
            # unsupported mixed 33533/53335 counts. Both trials share the
            # original node budget; no trial may read a later publication.
            trials, unvisited = [], []
            for scheme_index, subdivision in enumerate(_LEADING_SUBDIVISIONS):
                if budget[0] <= 0:
                    unvisited = list(_LEADING_SUBDIVISIONS[scheme_index:])
                    break
                trial = _model_tree(kind, points, wing, events, confirmed, segment,
                                    budget, parent_type, parent_leg_index,
                                    terminal_scope, subdivision)
                trials.append(trial)
                if trial.get("direct_legs_supported"):
                    break
            if not trials:
                node["reason"] = "tree_node_budget"
                return node
            # Missing detail is not a violation. Prefer an unresolved/partial
            # scheme to a different scheme's known sampled-model mismatch.
            rank = {"not_supported": 0, "unresolved": 1, "partial": 2}
            chosen = max(trials, key=lambda x: (bool(x.get("direct_legs_supported")),
                                                rank[x["status"]]))
            if unvisited and chosen['status'] == 'not_supported':
                # Failure of the tried scheme is not failure of a different
                # whole scheme that the shared budget never allowed us to see.
                node['reason'] = 'tree_node_budget'
                chosen = node
            chosen["subdivision_trials"] = [
                {"subdivision": x.get("diagonal_subdivision"),
                 "status": x["status"],
                 "direct_legs_supported": x.get("direct_legs_supported", False)}
                for x in trials] + [
                    {'subdivision': x, 'status': 'unresolved',
                     'direct_legs_supported': False, 'reason': 'tree_node_budget'}
                    for x in unvisited]
            return chosen
        if leading_subdivision not in _LEADING_SUBDIVISIONS:
            raise ValueError("unsupported leading subdivision")
        node["diagonal_subdivision"] = leading_subdivision
        node["subdivision_basis"] = ("source_described_alternative_strict_definition_unsettled"
                                      if leading_subdivision == "5-3-5-3-5"
                                      else "source_described_five_zigzag_subset")
    if kind in ("diagonal", "flag"):
        node["reason"] = "geometry_only_model_not_implemented"
        return node
    index = WINGS.index(wing)
    if not index:
        node["reason"] = "no_finer_pivot_scale"
        return node
    if budget[0] <= 0:
        node["reason"] = "tree_node_budget"
        return node
    lower_wing = WINGS[index-1]
    labels = _point_labels(kind, len(points))[1:]
    for j, (a, b) in enumerate(zip(points, points[1:])):
        allowed = _internal_types(kind, j, leading_subdivision)
        chain, measured = _internal_chain(a, b, events.get(lower_wing, []), confirmed, segment)
        leg = {"label": labels[j], "from_t": a["t"], "to_t": b["t"],
               "direction": "up" if b["p"] > a["p"] else "down",
               "degree": f"wing_{lower_wing}", "allowed_types": list(allowed),
               "endpoints_measured": bool(measured),
               "observed_count": len(chain)-1 if measured else None,
               "status": "unresolved", "models": []}
        if budget[0] <= 0:
            leg["reason"] = "tree_node_budget"
        elif not measured:
            leg["reason"] = "exact_endpoints_unavailable"
        elif len(chain) < 4:
            # One measured swing is a resolution limit, not a failed internal
            # Elliott model. It must stay unresolved rather than invalidate a
            # coarser constituent whose external model is actually measured.
            leg["reason"] = "insufficient_internal_resolution"
        else:
            shapes = (_shapes(chain) + _complex_shapes(chain) + combination_shapes(chain) +
                      _ending_shapes(chain) + _leading_shapes(chain))
            pending_constituents, unvisited_shapes = False, False
            for child_kind, _, _, geometry in shapes:
                if geometry or child_kind not in allowed:
                    continue
                if budget[0] <= 0:
                    pending_constituents, unvisited_shapes = True, True
                    break
                child = _model_tree(child_kind, chain, lower_wing, events,
                                    confirmed, segment, budget, kind, j,
                                    terminal_scope and (kind not in _COMPLEX_TYPES
                                                       or j == len(points)-2))
                # An outline alone must not turn an unsupported impulse into a
                # supposedly supported complex correction. Require constituents.
                requires_constituents = child_kind in _COMPLEX_TYPES + ("ending_diagonal", "leading_diagonal")
                if child.get('qualification_status') == 'unresolved':
                    pending_constituents = True
                elif not requires_constituents or child.get("direct_legs_supported"):
                    leg["models"].append(child)
                elif child['status'] != 'not_supported':
                    pending_constituents = True
            viable = [m for m in leg["models"] if m["status"] != "not_supported"]
            if viable:
                leg["status"] = "supported_partial"
            elif pending_constituents:
                leg['reason'] = 'tree_node_budget' if unvisited_shapes else 'constituent_detail_unresolved'
            elif leg["models"]:
                leg["status"], leg["reason"] = "not_supported", "descendant_not_supported"
            elif any(s[0] == "diagonal" for s in shapes):
                leg["reason"] = "diagonal_internals_not_implemented"
            else:
                leg["status"], leg["reason"] = "not_supported", "no_supported_sampled_model"
        node["legs"].append(leg)
    node["status"] = ("not_supported" if any(x["status"] == "not_supported" for x in node["legs"])
                      else "partial")
    node["direct_legs_supported"] = all(x["status"] == "supported_partial" for x in node["legs"])
    assignment = constituent_assignment(kind, node['legs'])
    if assignment is not None:
        node['constituent_assignment'] = assignment
        node['grammar_policy'] = ('source_observational_single_zigzag_combination_subset'
                                  if kind in COMBINATIONS else
                                  'conservative_one_complex_leg_E_triangle_subset')
        if assignment['status'] != 'supported_partial':
            node['direct_legs_supported'] = False
            node['status'] = 'not_supported' if assignment['status'] == 'not_supported' else 'partial'
            node['reason'] = assignment['reason']
    return node


def _wave_measurements(kind, points, wing, available_at=None):
    """Arithmetic comparisons only; no tolerance or success probability inferred."""
    if kind == "impulse":
        pairs = ((0, 1, "1"), (2, 3, "3"), (4, 5, "5"))
        ratios = (("3", "1"), ("5", "1"), ("5", "3"))
    elif kind in _SIMPLE_CORRECTIONS:
        pairs = ((0, 1, "A"), (1, 2, "B"), (2, 3, "C"))
        ratios = (("B", "A"), ("C", "A"))
    elif kind in ("leading_diagonal", "ending_diagonal") + TRIANGLES + _COMPLEX_TYPES:
        names = _point_labels(kind, len(points))[1:]
        pairs = tuple((j, j+1, name) for j, name in enumerate(names))
        if kind in ("leading_diagonal", "ending_diagonal"):
            ratios = (("2", "1"), ("3", "1"), ("4", "2"), ("5", "1"), ("5", "3"))
        elif kind in TRIANGLES:
            ratios = tuple(zip(names[1:], names[:-1]))
        else:
            ratios = (("Y", "W"),) if len(points) == 4 else (("Y", "W"), ("Z", "W"), ("Z", "Y"))
    else:
        pairs, ratios = (), ()
    if not pairs:
        return None
    lengths = {name: abs(points[b]["p"]-points[a]["p"]) for a, b, name in pairs}
    labels = _point_labels(kind, len(points))
    return {"degree": f"wing_{wing}", "parent_model_type": kind,
            "available_at": available_at, "basis_status": "measured_reference",
            "author_verified": False,
            "basis": "arithmetic_price_distance_not_percentage_or_log_scale",
            "lengths": [{"wave": name, "value": lengths[name],
                         "formula": f"abs(P{b} - P{a})",
                         "source_points": [dict(points[j], index=j, label=labels[j]) for j in (a, b)],
                         "available_at": available_at}
                        for a, b, name in pairs],
            "ratios": [{"comparison": f"{a}/{b}",
                        "value": lengths[a]/lengths[b] if lengths[b] else None,
                        "formula": f"length({a}) / length({b})",
                        "available_at": available_at} for a, b in ratios],
            "equality_tolerance": None, "not_a_validation_rule": True}


def _condition_policy(kind, points, confirmed, tree, geometry):
    """Publication-time contract, NOT inferred author entry/stop conditions.

    Structural recognition belongs to the existing bounded grammar. Lifecycle
    origin cancellation remains an engineering policy for every model family.
    Deliberately do not substitute C/D, 3/4 or a trendline for a trade trigger.
    """
    family = ("geometry" if geometry else "diagonal" if kind in
              ("leading_diagonal", "ending_diagonal") else "triangle" if kind in TRIANGLES
              else "combination" if kind in COMBINATIONS else "multiple_zigzag"
              if kind in _COMPLEX_TYPES else "impulse" if kind == "impulse" else "abc")
    return {"version": 3, "model_family": family, "available_at": confirmed,
            "author_verified": False,
            "author_entry_filter": {
                "evidence_status": "primary_text_principle_confirmed",
                "scope": "conservative_long_after_five_waves_down_not_all_author_trades",
                "structural_match": kind == "impulse" and points[0]["kind"] == "H" and not geometry,
                "match_is_author_setup_validation": False,
                "state": ("blocked_unverified_breakout" if kind == "impulse" and
                          points[0]["kind"] == "H" and not geometry else "outside_implemented_scope"),
                "entry_allowed": False,
                "principle": "five_waves_alone_are_not_entry_require_sloping_line_breakout",
                "breakout_observed": None,
                "line": None, "stop_price": None,
                "implementation_readiness": {
                    "status": "blocked_pending_source_and_market_validation",
                    "entry_timing": None,
                    "line_time_axis": None,
                    "breakout_equality_rule": None,
                    "paired_market_annotations": "not_established",
                    "annotation_audit_is_author_verification": False,
                    "not_connected_to_engine": True},
                "stop_principle": "below_low_in_cited_long_examples_not_computed_P0",
                "unresolved": ["line_anchor_selection", "linear_or_log_scale",
                               "wick_or_close_breakout", "stop_low_selection", "stop_offset"],
                "sources": ["https://t.me/igorcryptotrader/2885",
                            "https://t.me/igorcryptotrader/2057",
                            "https://t.me/igorcryptotrader/4674"],
                "exception_source": "https://t.me/igorcryptotrader/999",
                "available_at": confirmed,
                "not_a_signal": True},
            "recognition": {"basis_status": "bounded_research_grammar",
                            "internal_status_at_publication": tree["status"],
                            "not_trade_confirmation": True},
            "trade_confirmation": {"status": "unresolved", "condition": None,
                                   "reason": "author_chart_anchors_and_trigger_not_verified"},
            "continuation_cancellation": {
                "basis_status": "engineering_policy", "formula": "P0",
                "price": points[0]["p"],
                "operator": "low < P0" if points[0]["kind"] == "L" else "high > P0",
                "evaluation": "subsequent_closed_bars_wick_strictly_through_origin",
                "right_wing_check": "known_at_publication_never_backdated",
                "not_a_trade_stop": True, "does_not_erase_historical_shape": True},
            "sloping_boundary_trigger": {"status": "unresolved", "condition": None,
                                         "reason": "no_verified_author_breakout_rule"}}


def _pattern(kind, label, expected, geometry, points, wing, lower, confirmed, segment,
             events=None):
    labels = _point_labels(kind, len(points))
    tree = _model_tree(kind, points, wing, events or {}, confirmed, segment)
    if kind == "leading_diagonal" and tree.get("diagonal_subdivision"):
        expected = tuple(int(x) for x in tree["diagonal_subdivision"].split("-"))
    assignment = tree.get('constituent_assignment', {})
    if kind in COMBINATIONS + TRIANGLES and assignment.get('selected_types'):
        five_swing = ('impulse', 'ending_diagonal', 'leading_diagonal',
                      'triple_zigzag', 'triple_three') + TRIANGLES
        expected = tuple(5 if item in five_swing else 3 for item in assignment['selected_types'])
    legs = _subwaves(points, lower, expected, confirmed)
    verified = bool(expected) and all(x["count_verified"] for x in legs)
    identifier = f'{kind}:w{wing}:' + ":".join(str(p["t"]) for p in points)
    sign = 1 if points[0]["kind"] == "L" else -1
    evidence = {"pivot_wing": wing, "lower_pivot_wing": WINGS[WINGS.index(wing)-1]
                if wing > 1 else None, "segment_id": segment,
                "external_structure": True, "geometry_only": geometry,
                "count_verified": verified, "elliott_fully_validated": False,
                "expected_counts": list(expected),
                "internal_validation": tree["status"],
                "internal_models_supported": tree.get("direct_legs_supported", False),
                "parent_context_verified": False,
                "invalidation_rule": "subsequent wick strictly through pattern origin",
                "pivot_confirmations": [p["confirmed_at"] for p in points]}
    if tree.get('grammar_policy'):
        evidence['grammar_policy'] = tree['grammar_policy']
    evidence["condition_policy"] = _condition_policy(kind, points, confirmed, tree, geometry)
    measurements = _wave_measurements(kind, points, wing, confirmed)
    if measurements is not None:
        evidence["wave_measurements"] = measurements
    if kind == "impulse":
        q = [sign*p["p"] for p in points]
        evidence.update({"wave_lengths": [q[1]-q[0], q[3]-q[2], q[5]-q[4]],
                         "wave3_not_shortest": True, "wave4_no_wave1_overlap": True})
    if kind in _COMPLEX_TYPES:
        evidence.update({"complex_correction_subset": ("whole_double_or_triple_three" if kind in COMBINATIONS
                                                        else "progressing_double_or_triple_zigzag"),
                         "constituents_required": True,
                         "not_a_sideways_combination_classifier": kind not in COMBINATIONS})
    if kind == "ending_diagonal":
        form = tree.get('diagonal_form')
        evidence.update({"ending_diagonal_subset": f"{form}_overlapping_zigzags",
                         "diagonal_form": form,
                         "diagonal_boundary": tree.get('diagonal_boundary'),
                         "source_convention": tree.get('source_convention'),
                         "qualification_status": tree.get('qualification_status'),
                         "qualification_reason": tree.get('qualification_reason'),
                         "disputed_research_only": form == 'expanding',
                         "constituents_required": True,
                         "terminal_parent_position_required": True,
                         "root_parent_position_unresolved": True})
    if kind == "leading_diagonal":
        form = _leading_diagonal_form(points)
        evidence.update({"leading_diagonal_subset": f"{form}_overlapping_zigzags" if form else None,
                         "diagonal_form": form,
                         "diagonal_subdivision": tree.get("diagonal_subdivision"),
                         "subdivision_basis": tree.get("subdivision_basis"),
                         "constituents_required": True,
                         "initial_parent_position_required": True,
                         "root_parent_position_unresolved": True,
                         "alternative_53535_not_implemented": False,
                         "source_definition_not_exhaustive": True})
    if kind in TRIANGLES:
        evidence.update({'triangle_form': kind,
                         'running_beyond_origin': (sign*points[2]['p'] < sign*points[0]['p']),
                         'parent_position_required': True,
                         'constituent_assignment': tree.get('constituent_assignment')})
    return {"id": identifier, "type": kind, "label": label,
            "status": "candidate" if tree.get("direct_legs_supported") and not geometry
            and kind not in ("ending_diagonal", "leading_diagonal") + TRIANGLES
            else "structural_only",
            "points": [{"t": p["t"], "p": p["p"], "label": labels[j]}
                       for j, p in enumerate(points)],
            "direction": "up" if sign == 1 else "down", "confirmed_at": confirmed,
            "degree": f"wing_{wing}", "evidence": evidence,
            "warnings": ["Geometry only; not an Elliott diagonal or validated wave count."]
            if geometry else [_COUNT_WARNING,
                "Internal tree checks a conservative sampled subset; unresolved leaves, "
                "other diagonal variants, general combinations and higher context are not fully validated."],
            "subwaves": legs, "model_tree": tree,
            "invalidation_price": points[0]["p"], "invalidated_at": None,
            "disconnected_at": None}


def _levels(pattern):
    """Model-specific measurements, never automatic entry/stop instructions.

    All sources are frozen publication points. Ratios retained from the old
    research overlay are labelled assumptions, not rules extracted from video.
    No universal Elliott target is inferred for triangles or geometric wedges.
    """
    kind = pattern["type"]
    if kind == "sweep":
        return []
    p = [x["p"] for x in pattern["points"]]
    definitions = []

    def add(price, level_kind, label, formula, indices, basis,
            role="reference", coefficient=None):
        item = {"pattern_id": pattern["id"], "price": price,
                "kind": level_kind, "label": label, "degree": pattern["degree"],
                "role": role, "parent_model_type": kind, "formula": formula,
                "source_points": [dict(pattern["points"][j], index=j) for j in indices],
                "basis": basis, "available_at": pattern["confirmed_at"],
                "basis_status": ("engineering_policy" if role == "continuation_invalidation"
                                 else "research_assumption" if coefficient is not None
                                 or "assumption" in basis or "equality" in basis
                                 else "measured_reference"),
                "author_verified": False,
                "not_a_trade_stop": True}
        if coefficient is not None:
            item["coefficient"] = coefficient
        definitions.append(item)

    supported = ("impulse", "zigzag", "flat", "expanded_flat", "running_flat",
                 "diagonal", "ending_diagonal", "leading_diagonal", "flag") + TRIANGLES + _COMPLEX_TYPES
    if kind not in supported:
        return []
    add(p[0], "invalidation", "Continuation hypothesis origin (not a trade stop)",
        "P0", [0], "existing_continuation_hypothesis_policy",
        "continuation_invalidation")
    if kind in COMBINATIONS:
        for index in range(1, len(p), 2):
            add(p[index], 'boundary', 'Combination: measured component end (not a target)',
                f'P{index}', [index], 'measured_combination_component_boundary')
    elif kind in _COMPLEX_TYPES:
        last_start = len(p)-2
        last_name = "Y" if len(p) == 4 else "Z"
        for start, name in ((0, "W"),) if len(p) == 4 else ((0, "W"), (2, "Y")):
            add(p[last_start]+p[start+1]-p[start], "equality",
                f"{last_name} = {name} (reference)",
                f"P{last_start} + (P{start+1} - P{start})",
                [last_start, start+1, start], "component_equality_reference")
    elif kind == "impulse":
        for start, name in ((0, "1"), (2, "3")):
            add(p[4]+p[start+1]-p[start], "equality", f"5 = {name} (reference)",
                f"P4 + (P{start+1} - P{start})", [4, start+1, start],
                "wave_length_equality_reference")
        add(p[4]+1.618*(p[1]-p[0]), "projection", "5 = 1.618 x 1 (research assumption)",
            "P4 + 1.618 * (P1 - P0)", [4, 1, 0], "legacy_research_ratio", coefficient=1.618)
    elif kind in _SIMPLE_CORRECTIONS:
        name = "Zigzag" if kind == "zigzag" else "Flat"
        add(p[2]+p[1]-p[0], "equality", f"{name}: C = A (reference)",
            "P2 + (P1 - P0)", [2, 1, 0], "wave_length_equality_reference")
        # Keep this old exploratory ratio only for the zigzag, not every ABC.
        if kind == "zigzag":
            add(p[2]+1.618*(p[1]-p[0]), "projection",
                "Zigzag: C = 1.618 x A (research assumption)",
                "P2 + 1.618 * (P1 - P0)", [2, 1, 0],
                "legacy_research_ratio", coefficient=1.618)
        if kind != "zigzag":
            add(p[1], "boundary", "Flat: measured A end (reference, not confirmation)",
                "P1", [1], "measured_flat_boundary")
    elif kind in TRIANGLES:
        add(p[3], "boundary", "Triangle: measured C boundary (no breakout rule)",
            "P3", [3], "measured_triangle_boundary")
        add(p[4], "boundary", "Triangle: measured D boundary (no breakout rule)",
            "P4", [4], "measured_triangle_boundary")
    elif kind in ("ending_diagonal", "leading_diagonal"):
        name = "Ending" if kind == "ending_diagonal" else "Leading"
        for j in (3, 4):
            add(p[j], "boundary", f"{name} diagonal: measured point {j} (reference)",
                f"P{j}", [j], f"partial_{kind}_measured_boundary")
    elif kind == "diagonal":
        add(p[3], "boundary", "Wedge: measured point 3 (geometry only)",
            "P3", [3], "geometry_only_measured_boundary")
        add(p[4], "boundary", "Wedge: measured point 4 (geometry only)",
            "P4", [4], "geometry_only_measured_boundary")
    elif kind == "flag":
        add(p[4]+p[1]-p[0], "measured_move", "Flag: pole from point 4 (geometric assumption)",
            "P4 + (P1 - P0)", [4, 1, 0], "geometry_only_measured_move_assumption")
        add(p[3], "boundary", "Flag: measured point 3 (no breakout rule)",
            "P3", [3], "geometry_only_measured_boundary")
    # Retained only for impulse/zigzag: arithmetic full-span references, not
    # mandatory wave-2/4 retracements or author-specific entry zones.
    if kind in ("impulse", "zigzag"):
        last = len(p)-1
        for ratio in (.382, .618):
            add(p[-1]-ratio*(p[-1]-p[0]), "retracement",
                f"{ratio} measured full span (research assumption)",
                f"P{last} - {ratio} * (P{last} - P0)", [last, 0],
                "legacy_research_ratio", coefficient=ratio)
    return definitions


def _zone(kind, low, high, direction, bar, step, segment, sources):
    """An OHLC price construction, never evidence of untraded prices/orders.

    For FVG the middle candle may trade throughout the marked range. Offsets
    are relative to the publication candle, stable across rolling windows.
    """
    up = direction == "up"
    fvg = kind == "fvg"
    a, b = ("A", "C") if fvg else ("A", "B")
    formula = f"{b}.low > {a}.high" if up else f"{b}.high < {a}.low"
    return {"id": f"{kind}:{direction}:{bar.t}", "type": kind, "low": low,
            "high": high, "remaining_low": low, "remaining_high": high,
            "t": bar.t, "direction": direction, "created_at": _close(bar, step),
            "confirmed_at": _close(bar, step), "bar_time": bar.t,
            "segment_id": segment, "status": "open", "filled_fraction": 0.0,
            "first_touch_at": None, "first_reach_at": None,
            "gap_through_at": None, "filled_at": None, "disconnected_at": None,
            "definition": {
                "version": 1, "basis_status": "ohlc_price_construction",
                "author_verified": False, "available_at": _close(bar, step),
                "condition": formula,
                "bounds_formula": f"[{a}.high, {b}.low]" if up else f"[{b}.high, {a}.low]",
                "source_candles": [
                    {"label": chr(65+j), "offset": j-len(sources)+1,
                     "t": x.t, "o": x.o, "h": x.h, "l": x.l, "c": x.c,
                     "available_at": _close(x, step)} for j, x in enumerate(sources)],
                "middle_candle_excluded_from_boundary_test": fvg,
                "requires_continuous_segment": True,
                "proves_no_trades": False, "proves_orders": False,
                "proves_stops": False, "proves_liquidations": False,
                "is_author_balance": False},
            "fill_policy": {
                "metric": "directional_wick_reach_not_traded_volume_or_coverage",
                "formula": "max(previous, clamp((high - bar.low) / (high - low), 0, 1))" if up
                           else "max(previous, clamp((bar.high - low) / (high - low), 0, 1))",
                "first_touch_requires": "bar.high >= low and bar.low <= high",
                "filled_means": "far_boundary_reached_or_passed_not_all_prices_traded",
                "evaluation": "subsequent_closed_bars_same_continuous_segment"}}


def _update_zone(zone, bar, close):
    if zone["filled_at"] is not None or zone["disconnected_at"] is not None:
        return
    width = zone["high"]-zone["low"]
    penetration = (zone["high"]-bar.l if zone["direction"] == "up"
                   else bar.h-zone["low"])
    fraction = max(zone["filled_fraction"], min(1.0, max(0.0, penetration/width)))
    if penetration >= 0:
        if zone["first_reach_at"] is None:
            zone["first_reach_at"] = close
        intersects = bar.h >= zone["low"] and bar.l <= zone["high"]
        if intersects and zone["first_touch_at"] is None:
            zone["first_touch_at"] = close
        if not intersects and zone["gap_through_at"] is None:
            zone["gap_through_at"] = close
    zone["filled_fraction"] = fraction
    if zone["direction"] == "up":
        zone["remaining_high"] = zone["high"]-fraction*width
    else:
        zone["remaining_low"] = zone["low"]+fraction*width
    if fraction >= 1:
        zone["status"], zone["filled_at"] = "filled", close
    elif fraction > 0:
        zone["status"] = "partial"


def analyze(candles, step, anchor=None):
    """Return JSON-safe patterns, levels, zones, summary and warnings. See module docstring."""
    data, total = _validate(candles, step, anchor)
    warnings = [_DISCLAIMER, "Only supplied closed bars are analyzed; no live-bar inference."]
    if total > MAX_BARS:
        warnings.append("History truncated to the latest 500 bars; older hypotheses are unavailable.")
    chains = {w: [] for w in WINGS}
    events = {w: [] for w in WINGS}
    patterns, zones, seen, untouched = [], [], set(), {}
    segment, segment_start, gaps = 0, 0, 0
    published = 0
    for k, bar in enumerate(data):
        close = _close(bar, step)
        if k and not continuous_step(data[k-1], bar, step, anchor):
            gaps += 1
            segment += 1
            segment_start = k
            for p in patterns:
                if p["status"] in _LIVE:
                    p["status"], p["disconnected_at"] = "disconnected", close
            for z in zones:
                if z["filled_at"] is None and z["disconnected_at"] is None:
                    z["disconnected_at"] = close
                    z["status"] = "disconnected"
            chains = {w: [] for w in WINGS}
            events = {w: [] for w in WINGS}
            untouched = {}
        for p in patterns:
            if p["status"] not in _LIVE:
                continue
            broken = (bar.l < p["invalidation_price"] if p["direction"] == "up"
                      else bar.h > p["invalidation_price"])
            if broken:
                p["status"], p["invalidated_at"] = "invalidated", close
        for z in zones:
            _update_zone(z, bar, close)
        # Consume levels on their FIRST penetration, including a breakout close.
        for key, old in list(untouched.items()):
            high = old["kind"] == "H"
            penetrated = bar.h > old["p"] if high else bar.l < old["p"]
            if not penetrated:
                continue
            del untouched[key]
            reclaimed = bar.c < old["p"] if high else bar.c > old["p"]
            if not reclaimed:
                continue
            identifier = f'sweep:{old["kind"]}:{old["t"]}:{bar.t}'
            if identifier in seen:
                continue
            seen.add(identifier)
            patterns.append({"id": identifier, "type": "sweep", "label": "Price proxy sweep",
                             "status": "observed", "points": [
                                 {"t": old["t"], "p": old["p"], "label": "confirmed extreme"},
                                 {"t": bar.t, "p": bar.h if high else bar.l, "label": "sweep"}],
                             "direction": "down" if high else "up", "confirmed_at": close,
                             "degree": "price_event", "evidence": {
                                 "segment_id": segment, "extreme_confirmed_at": old["confirmed_at"],
                                 "close_back_inside": True, "price_proxy_only": True,
                                 "definition": {
                                     "basis_status": "ohlc_price_proxy", "author_verified": False,
                                     "condition": "H > P and C < P" if high else "L < P and C > P",
                                     "reference": {"t": old["t"], "p": old["p"],
                                                   "available_at": old["confirmed_at"]},
                                     "event_candle": {"t": bar.t, "o": bar.o, "h": bar.h,
                                                      "l": bar.l, "c": bar.c},
                                     "available_at": close, "first_penetration_only": True,
                                     "proves_orders": False, "proves_stops": False,
                                     "proves_liquidations": False},
                                 "count_verified": False, "elliott_fully_validated": False},
                             "warnings": ["Price proxy only; no liquidity/order-flow confirmation."],
                             "subwaves": [], "invalidated_at": None, "disconnected_at": None})
            published += 1
        for wing in WINGS:
            i = k-wing
            if i-wing < segment_start:
                continue
            point = _pivot(data, i, wing, close, segment)
            if point is None:
                continue
            events[wing].append(point)
            # A wider-scale confirmation must not resurrect an already pierced level.
            key = (point["kind"], point["t"])
            pierced = any((x.h > point["p"] if point["kind"] == "H" else x.l < point["p"])
                          for x in data[i+1:k+1])
            if key not in untouched and not pierced:
                untouched[key] = point
            if not _append(chains[wing], point):
                continue
            lower = events[WINGS[WINGS.index(wing)-1]] if wing > 1 else []
            for size in (4, 6):
                if len(chains[wing]) < size:
                    continue
                points = chains[wing][-size:]
                for kind, label, expected, geometry in (_shapes(points) + _complex_shapes(points) + combination_shapes(points) +
                                                        _ending_shapes(points) + _leading_shapes(points)):
                    p = _pattern(kind, label, expected, geometry, points, wing, lower,
                                 close, segment, events)
                    # Never publish W-X-Y based on its silhouette alone.
                    if kind in _COMPLEX_TYPES + ("ending_diagonal", "leading_diagonal") and not p["evidence"]["internal_models_supported"]:
                        continue
                    if p["id"] in seen:
                        continue
                    seen.add(p["id"])
                    # A violation during right-wing confirmation is known NOW, not backdated.
                    if any((x.l < p["invalidation_price"] if p["direction"] == "up"
                            else x.h > p["invalidation_price"])
                           for x in data[points[-1]["i"]+1:k+1]):
                        p["status"], p["invalidated_at"] = "invalidated", close
                    patterns.append(p)
                    published += 1
        if k > segment_start:
            previous = data[k-1]
            if bar.l > previous.h:
                zones.append(_zone("price_gap", previous.h, bar.l, "up", bar, step, segment, data[k-1:k+1]))
            elif bar.h < previous.l:
                zones.append(_zone("price_gap", bar.h, previous.l, "down", bar, step, segment, data[k-1:k+1]))
        if k >= segment_start+2:
            previous = data[k-2]
            if bar.l > previous.h:
                zones.append(_zone("fvg", previous.h, bar.l, "up", bar, step, segment, data[k-2:k+1]))
            elif bar.h < previous.l:
                zones.append(_zone("fvg", bar.h, previous.l, "down", bar, step, segment, data[k-2:k+1]))
        # Prune throughout replay, not merely on serialization.
        if len(patterns) > MAX_PATTERNS:
            patterns = patterns[-MAX_PATTERNS:]
        if len(zones) > MAX_ZONES:
            zones = zones[-MAX_ZONES:]
    if gaps:
        warnings.append(f"{gaps} real time gap(s): independent segments, no cross-gap fills or counts.")
    if published > MAX_PATTERNS:
        warnings.append("Pattern retention capped at the latest 60 publications.")
    result = enrich_analysis({"patterns": patterns, "levels": [], "zones": zones,
            "zone_policy": {
                "version": 1, "input": "supplied_closed_OHLC_only_for_these_features",
                "author_balance": {"status": "unresolved", "formula": None,
                                   "zones_produced": False,
                                   "reason": "author_construction_and_chart_anchors_not_verified"},
                "liquidity_evidence": {
                    "status": "not_observed_from_OHLC", "orders": False,
                    "stops": False, "liquidations": False, "untraded_prices": False,
                    "required_data": {
                        "displayed_orders": "time_synchronized_order_book_updates_and_snapshots",
                        "executions": "complete_trade_tape_for_the_venue_and_interval",
                        "liquidations": "documented_venue_liquidation_feed_with_coverage_limits",
                        "hidden_stops": "not_provable_from_public_OHLC_or_order_book"}},
                "retention": {"bars": MAX_BARS, "zones": MAX_ZONES,
                              "absence_is_not_fill": True}},
            "summary": {"main_candidate_id": None,
                        "as_of": _close(data[-1], step) if data else None,
                        "bars_analyzed": len(data), "segments": segment+1 if data else 0,
                        "patterns_retained": len(patterns), "research_only": True},
            "warnings": warnings})
    # Rank first: an older, better-supported main must retain its levels even
    # when newer historical publications exhaust the 180-level budget.
    patterns = result['patterns']
    main_id = result['summary']['main_candidate_id']
    main = next((p for p in patterns if p['id'] == main_id), None)
    ordered = ([main] if main else []) + [p for p in reversed(patterns) if p is not main]
    result['levels'] = [level for p in ordered for level in _levels(p)][:MAX_LEVELS]
    return result
