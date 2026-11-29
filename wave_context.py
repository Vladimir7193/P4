"""Bounded, stateless engineering annotations; not Elliott validation or odds.

enrich_analysis(result) and enrich_timeframes(analyses, steps) return new JSON
objects. Publication snapshots exclude mutable lifecycle fields. All links are
retained-window inferences, never claims about unseen history or actual degree.
"""
import copy
import math

LIMIT = 60
LIVE = {"candidate", "structural_only"}
POLICY = "engineering_policy_v1_not_elliott_doctrine"


def _clean(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _points(p):
    pts = p.get("points", [])
    if not isinstance(pts, list) or len(pts) < 2 or len(pts) > 32:
        return []
    if not all(isinstance(x, dict) and _number(x.get("t")) and
               _number(x.get("p")) for x in pts):
        return []
    return [(x["t"], x["p"]) for x in pts]


def _known(p, at):
    pts = _points(p)
    pub = p.get("confirmed_at")
    return bool(_number(at) and _number(pub) and pub <= at and pts and
                all(a[0] < b[0] for a, b in zip(pts, pts[1:])) and pts[-1][0] <= pub)


def _closed(p, at):
    return [key for key in ("invalidated_at", "disconnected_at")
            if _number(p.get(key)) and p[key] <= at]


def _live(p, at, historical=False):
    if not _known(p, at) or _closed(p, at):
        return False
    if p.get("status") in LIVE:
        return True
    # Reconstruct only explicitly timed terminal states, never missing evidence.
    key = {"invalidated": "invalidated_at", "disconnected": "disconnected_at"}.get(p.get("status"))
    return bool(historical and key and _number(p.get(key)) and p[key] > at)


def _wing(p):
    value = p.get("evidence", {}).get("pivot_wing")
    return value if _number(value) and value > 0 else None


def _order(p):
    return (p.get("confirmed_at") if _number(p.get("confirmed_at")) else -1,
            str(p.get("id", "")))


def _family(p):
    e, pts = p.get("evidence", {}), _points(p)
    if not pts or e.get("segment_id") is None or _wing(p) is None or p.get("direction") not in ("up", "down"):
        return None
    return (e["segment_id"], _wing(p), p["direction"], pts[0])


def enrich_analysis(result):
    """Copy and annotate <=60 latest publications; never promote input status.

    Rank: internal support, candidate status, anchor count, publication recency,
    then ID ascending. This is lexicographic display preference, not confidence.
    """
    out = _clean(copy.deepcopy(result))
    summary = out.setdefault("summary", {})
    at = summary.get("as_of")
    original = out.get("patterns", [])
    pats = sorted(original, key=_order)[-LIMIT:]
    out["patterns"] = pats
    eligible = [p for p in pats if _live(p, at)]
    def key(p):
        return (-int(p.get("evidence", {}).get("internal_models_supported") is True),
                -int(p.get("status") == "candidate"), -len(_points(p)),
                -p["confirmed_at"], str(p.get("id", "")))
    eligible.sort(key=key)
    summary["main_candidate_id"] = eligible[0]["id"] if eligible else None
    out["ranking"] = {"policy": POLICY, "criteria": ["internal_support_desc",
        "candidate_before_structural_only", "anchor_count_desc", "publication_time_desc", "id_asc"],
        "ordered_ids": [p["id"] for p in eligible], "status_promotion": False}
    events, links = [], []
    for p in pats:
        known = _known(p, at)
        pub = {k: copy.deepcopy(p[k]) for k in ("id", "type", "points", "degree", "direction", "confirmed_at", "evidence", "model_tree") if k in p}
        family = _family(p)
        same = [q for q in pats if q is not p and family is not None and
                _family(q) == family and _known(q, at)] if known else []
        p["context_policy"] = {"publication": pub, "publication_known": known,
            "family_key": list(family) if family else None,
            "alternative_ids": sorted(q["id"] for q in same),
            "parent_proof": False, "degree_state": "sampled_wing_not_established_degree",
            "lifecycle": "unpublished_or_missing_detail" if not known else
                ("gap_disconnected" if "disconnected_at" in _closed(p, at) else
                 "cancelled_by_invalidation" if "invalidated_at" in _closed(p, at) else
                 "active" if _live(p, at) else "unresolved_status"),
            "rank": next((i + 1 for i, q in enumerate(eligible) if q is p), None),
            "rank_basis": {"internal_support": p.get("evidence", {}).get("internal_models_supported") is True,
                           "candidate_status": p.get("status") == "candidate",
                           "anchor_count": len(_points(p)), "publication_time": p.get("confirmed_at"),
                           "eligible": _live(p, at)}}
        if not known:
            continue
        events.append({"kind": "publication", "id": p["id"], "at": p["confirmed_at"]})
        for terminal in _closed(p, at):
            events.append({"kind": "invalidation" if terminal == "invalidated_at" else "gap",
                           "id": p["id"], "at": p[terminal]})
        for old in same:
            a, b = _points(old), _points(p)
            if (old["confirmed_at"] < p["confirmed_at"] and old.get("type") == p.get("type")
                    and len(a) >= 2 and len(b) >= len(a) and a[:-1] == b[:len(a)-1]
                    and a[-1][0] < b[-1][0] and _live(old, p["confirmed_at"], True)
                    and _live(p, p["confirmed_at"], True)):
                links.append({"from": old["id"], "to": p["id"], "at": p["confirmed_at"],
                              "kind": "display_replacement", "cancels_old": False})
    out["evolution"] = {"policy": POLICY, "scope": "retained_window_only_no_persistence",
        "limit": LIMIT, "dropped_by_enrichment": max(0, len(original)-LIMIT),
        "events": sorted(events, key=lambda x: (x["at"], x["id"], x["kind"])),
        "links": links, "absence_is_not_cancellation": True,
        "publication_snapshot_excludes_mutable_status": True}
    return out


def _comparison(low, high, low_step, high_step):
    a, b, lw, hw = _points(low), _points(high), _wing(low), _wing(high)
    item = {"higher_id": high["id"], "published_at": high["confirmed_at"],
            "anchors": copy.deepcopy(high.get("points", [])), "parent_proof": False,
            "state": "unresolved", "reasons": [], "sampled_degree_state": "unresolved"}
    if lw is None or hw is None:
        item["reasons"].append("missing_sampled_wing")
    elif hw * high_step <= lw * low_step:
        item["sampled_degree_state"] = "conflict"
        item["reasons"].append("higher_tf_not_coarser_in_sampled_duration")
    else:
        item["sampled_degree_state"] = "compatible"
    contains = b[0][0] <= a[0][0] and a[-1][0] <= b[-1][0]
    prices = min(x[1] for x in b) <= min(x[1] for x in a) and max(x[1] for x in a) <= max(x[1] for x in b)
    if not contains or not prices:
        item["reasons"].append("no_full_anchor_time_price_containment")
    elif low.get("direction") not in ("up", "down") or high.get("direction") not in ("up", "down"):
        item["reasons"].append("missing_direction")
    elif item["sampled_degree_state"] == "compatible":
        item["state"] = "compatible" if low["direction"] == high["direction"] else "conflict"
        item["reasons"].append("direction_agrees" if item["state"] == "compatible" else "direction_differs_not_elliott_contradiction")
    item["reasons"].append("containment_and_direction_never_prove_parent_position")
    return item


def enrich_timeframes(analyses, steps):
    """Return tf->enriched result; caller guarantees same symbol and closed bars.

    Up to 8 nearest strictly higher sampling timeframes and 6 newest eligible
    higher publications per timeframe are inspected at EACH lower as_of.
    Future terminal events may reconstruct a live historical publication, but
    their times/status are never attached to the lower result.
    """
    out = {tf: enrich_analysis(result) for tf, result in sorted(analyses.items())}
    valid = lambda tf: _number(steps.get(tf)) and steps[tf] > 0
    for tf, result in out.items():
        at = result["summary"].get("as_of")
        higher = sorted((h for h in out if valid(tf) and valid(h) and steps[h] > steps[tf]),
                        key=lambda h: (steps[h], h))[:8]
        for p in result["patterns"]:
            context = {"policy": POLICY, "as_of": at, "state": "unresolved", "parent_proof": False,
                       "reasons": [], "comparisons": [], "bounds": {"timeframes": 8, "per_timeframe": 6}}
            p["higher_context"] = context
            if not _live(p, at):
                context["reasons"] = ["lower_not_live_or_missing_detail"]
                continue
            for h in higher:
                candidates = [q for q in out[h]["patterns"] if _live(q, at, True)]
                for q in sorted(candidates, key=_order, reverse=True)[:6]:
                    item = _comparison(p, q, steps[tf], steps[h])
                    item["higher_timeframe"] = h
                    context["comparisons"].append(item)
            states = {x["state"] for x in context["comparisons"]}
            if "conflict" in states:
                context["state"] = "conflict"
            elif "compatible" in states:
                context["state"] = "compatible"
            context["reasons"] = ["engineering_context_not_parent_validation" if states else
                                  "no_eligible_higher_publication_or_missing_step"]
    return out
