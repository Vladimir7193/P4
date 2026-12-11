"""Observational metadata only: never used by trading or delivery gates."""
import copy
import hashlib
import json
import math
from pathlib import Path

SCHEMA_VERSION = "event-observation-v1"
RULES_VERSION = "scanner-rules-observation-v1"
STATUS = {"off": "disabled", "pending": "queued", "sending": "sending",
          "sent": "api_accepted", "sent_revoked": "api_accepted_revoked",
          "unknown": "acceptance_unknown", "unknown_revoked": "acceptance_unknown_revoked",
          "failed": "send_failed", "expired": "expired", "revoked": "revoked",
          "p3_filtered": "experimental_p3_filtered"}

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def code_hash():
    root = Path(__file__).parent
    return digest({name: hashlib.sha256((root/name).read_bytes()).hexdigest()
                   for name in ("engine.py", "divergence.py", "p3_assessment.py", "manual_timeframes.py", "mtf_liquidity.py", "mtf_snapshot.py", "event_contract.py", "server.py", "stale_delivery.py")})

def freeze(data, candidate, now, market, prefix_hash, pending, implementation):
    data["event_type"] = "manual_candidate" if candidate else "baseline_code_entry"
    data["schema_version"] = SCHEMA_VERSION
    data["provenance"] = {"state": "captured_at_detection", "rules_version": RULES_VERSION,
        "rules_hash": digest(data["rules"]), "code_hash": implementation,
        "input_prefix_hash": prefix_hash, "timezone": "UTC",
        "anchor_7m": data["rules"].get("anchor_7m"),
        "author_rule_verified": None, "actual_fill": None}
    data["observed_times"] = {"detected_at": data["time"] if candidate else data.get("detected_at"),
        "bar_close_at": None if candidate else data.get("time"),
        "exchange_event_at": None, "received_at": None,
        "enqueued_at": now if pending else None}
    data["market_observation"] = copy.deepcopy(market) if market else None
    data["market_observation_scope"] = "latest_observed_message_for_symbol_not_proven_causal_to_trigger"
    data["price_semantics"] = {"entry": "not_calculated" if candidate else "closed_15s_confirmation_price_not_executable",
        "executable_entry": None, "bid": None, "ask": None, "depth": None,
        "actual_fill": None, "execution_assessment": "unknown"}
    data["assessment_provenance"] = {"p3": {"version": data.get("p3", {}).get("version"),
        "code_hash": implementation, "evaluated_at": now} if "p3" in data else None}
    return data

def project(data, table, ident, delivery, detail):
    out = copy.deepcopy(data)
    # Table identity establishes the stream, not the missing historical evidence.
    out.setdefault("event_type", "manual_candidate" if table == "manual_candidates" else "baseline_code_entry")
    out.setdefault("schema_version", "legacy_unknown")
    out.setdefault("provenance", {"state": "legacy_unknown_not_reconstructed", "rules_version": None,
        "rules_hash": None, "code_hash": None, "input_prefix_hash": None,
        "timezone": None, "anchor_7m": None, "author_rule_verified": None, "actual_fill": None})
    out.setdefault("observed_times", {k: None for k in ("detected_at", "bar_close_at", "exchange_event_at", "received_at", "enqueued_at")})
    out.setdefault("setup_timeframe_m", None)
    out.setdefault("setup_last_complete_bar_close_at", None)
    out.setdefault("mtf_reference", None)
    out.setdefault("mtf_assessment", None)
    out.setdefault("trigger_evidence", None)
    out.setdefault("price_semantics", {"entry": "legacy_unknown", "executable_entry": None,
        "bid": None, "ask": None, "depth": None, "actual_fill": None, "execution_assessment": "unknown"})
    out["id"], out["delivery"], out["detail"] = ident, delivery, detail
    out["notification"] = {"status": STATUS.get(delivery, "unknown"), "legacy_status": delivery,
        "human_delivery": "unknown", "read": "unknown", "execution": "unknown"}
    out["assessments"] = {"p3": {"provenance": "stored_experimental" if "p3" in data else "unknown", "version": data.get("p3", {}).get("version"), "evaluation": data.get("assessment_provenance", {}).get("p3"), "value": out.get("p3")},
        "mtf_liquidity": {"provenance": "stored_experimental" if "mtf_liquidity" in data else "unknown", "version": data.get("assessment_provenance", {}).get("mtf_liquidity", {}).get("version"), "evaluation": data.get("assessment_provenance", {}).get("mtf_liquidity"), "value": out.get("mtf_liquidity")}}
    return out

def percentiles(values):
    values = sorted(values)
    def at(q):
        if not values: return None
        x = (len(values)-1)*q
        lo, hi = math.floor(x), math.ceil(x)
        return values[lo] + (values[hi]-values[lo])*(x-lo)
    return {"n": len(values), "p50_ms": at(.5), "p95_ms": at(.95), "p99_ms": at(.99)}
