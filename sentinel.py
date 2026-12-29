"""Cohort Sentinel: a read-only audit of generated observational research data."""
import argparse
from collections import Counter
import json
import random
import sys
import urllib.request

SEEDS = (11, 29, 47, 83, 101)
FAULTS = {
    "clean": (),
    "feed-dropout": ("missingness",),
    "clock-shift": ("chronology",),
    "code-drift": ("coding",),
    "join-fanout": ("duplicates",),
    "compound": ("missingness", "chronology", "coding", "duplicates"),
}
BLOCK = 0.10


def generate(seed, scenario):
    """Each synthetic site has 100 rows; all planted faults preserve row counts."""
    rng = random.Random(seed)
    rows = []
    for site in ("North", "South"):
        for i in range(100):
            index = rng.randrange(10, 30)
            row = {"id": f"{site}-{i}", "site": site, "index": index,
                   "event": index + rng.randrange(1, 31), "code": "FOLLOWUP",
                   "outcome": int(rng.random() < 0.34)}
            rows.append(row)
    baseline = [r.copy() for r in rows]
    for i, row in enumerate(rows[100:]):
        faults = FAULTS[scenario]
        if "missingness" in faults and (i < 20 or (i < 60 and row["outcome"] == 1)):
            row["outcome"] = None
        if "chronology" in faults and 20 <= i < 40:
            row["event"] = row["index"] - 1
        if "coding" in faults and 40 <= i < 60:
            row["code"] = "LEGACY_FOLLOWUP"
        if "duplicates" in faults and 60 <= i < 80:
            row["id"] = rows[180 + i % 10]["id"]
    return baseline, rows


def profile(rows):
    return {s: {"rows": n} for s, n in sorted(Counter(r["site"] for r in rows).items())}


def rates(rows, check, site=None):
    rows = [r for r in rows if site is None or r["site"] == site]
    keys = Counter((r["site"], r["id"]) for r in rows)
    predicates = {
        "missingness": lambda r: r["outcome"] is None,
        "chronology": lambda r: not 0 <= r["event"] - r["index"] <= 30,
        "coding": lambda r: r["code"] != "FOLLOWUP",
        "duplicates": lambda r: keys[r["site"], r["id"]] > 1,
    }
    hits = sum(predicates[check](r) for r in rows)
    return {"flagged": hits, "rows": len(rows),
            "fraction": round(hits / len(rows), 4) if rows else None}


def followup(rows):
    """Illustrative complete-case rate, not an effect estimate."""
    ids = Counter((r["site"], r["id"]) for r in rows)
    counts = {}
    for site in profile(rows):
        valid = [r for r in rows if r["site"] == site and r["outcome"] is not None
                 and r["code"] == "FOLLOWUP" and 0 <= r["event"] - r["index"] <= 30
                 and ids[site, r["id"]] == 1]
        hits = sum(r["outcome"] for r in valid)
        counts[site] = {"positive": hits, "eligible": len(valid),
                        "rate": round(hits / len(valid), 4) if valid else None}
    return counts


def local_model(model):
    """Use exact JSON decisions from a local Ollama model; no cloud endpoint."""
    def decide(state, options):
        schema = {"type": "object", "properties": {"action": {"type": "string", "enum": options}},
                  "required": ["action"], "additionalProperties": False}
        payload = {"model": model, "stream": False, "format": schema,
                   "options": {"temperature": 0},
                   "messages": [{"role": "system", "content":
                       "You audit synthetic cohort quality. Choose one allowed next action. "
                       "Prefer investigating flagged checks by site, then finish once allowed. "
                       "Never infer a clinical conclusion. Return the action only as JSON."},
                       {"role": "user", "content": json.dumps({"state": state, "allowed": options})}]}
        req = urllib.request.Request("http://127.0.0.1:11434/api/chat",
                                     data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=12) as response:
            message = json.loads(response.read(65_537))["message"]["content"]
        return json.loads(message)
    return decide


def audit(seed, scenario, decide=None):
    baseline, rows = generate(seed, scenario)
    trace = [{"tool": "profile", "result": {"reference": profile(baseline),
                                            "current": profile(rows)}}]
    pending = list(FAULTS["compound"])
    evidence, drilled = {}, {}
    fallback = False
    for _ in range(9):  # four screens, at most four drill-downs, and finish
        followups = [k for k, v in evidence.items() if v["flagged"] and k not in drilled]
        options = ["slice:" + k for k in followups] + ["screen:" + k for k in pending]
        if not options:
            options = ["finish"]
        action = options[0]
        if decide is not None and not fallback:
            try:
                proposal = decide(json.loads(json.dumps(trace)), options[:])
                if not isinstance(proposal, dict) or set(proposal) != {"action"} or proposal["action"] not in options:
                    raise ValueError("Malformed or disallowed planner decision")
                action = proposal["action"]
            except (ValueError, KeyError, TypeError, OSError, UnicodeError):
                fallback = True
        if action == "finish":
            break
        tool, check = action.split(":")
        if tool == "screen":
            pending.remove(check)
            result = evidence[check] = rates(rows, check)
        else:
            result = drilled[check] = {site: rates(rows, check, site) for site in profile(rows)}
        trace.append({"tool": action, "result": result})
    if pending or set(drilled) != {k for k, v in evidence.items() if v["flagged"]}:
        raise RuntimeError("Audit did not finish all required checks")
    flagged = {k: data for k, data in drilled.items()
               if any(v["fraction"] >= BLOCK for v in data.values())}
    status = "hold" if flagged else "clear for this synthetic gate"
    result = {"scenario": scenario, "seed": seed, "planner": ("offline-fallback" if fallback
              else "local-model" if decide else "offline"), "status": status,
              "hold_reasons": sorted(flagged), "trace": trace,
              "study": {"reference": followup(baseline), "current": followup(rows)}}
    trace.append({"tool": "publish_audit", "result": {"status": status, "hold_reasons": sorted(flagged)}})
    return result


def benchmark():
    results = []
    for seed in SEEDS:
        for scenario, truth in FAULTS.items():
            run = audit(seed, scenario)
            profile_result = run["trace"][0]["result"]
            results.append({"seed": seed, "scenario": scenario, "expected_hold": bool(truth),
                            "agent_hold": run["status"] == "hold",
                            "baseline_hold": profile_result["reference"] != profile_result["current"],
                            "exact_fault_set": set(run["hold_reasons"]) == set(truth)})
    def score(field):
        return {label: sum((r["expected_hold"], r[field]) == pair for r in results)
                for label, pair in {"TP": (True, True), "TN": (False, False),
                                    "FP": (False, True), "FN": (True, False)}.items()}
    return {"runs": len(results), "offline_agent": score("agent_hold"),
            "row_count_baseline": score("baseline_hold"),
            "exact_fault_sets": sum(r["exact_fault_set"] for r in results), "runs_detail": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="compound", choices=FAULTS)
    parser.add_argument("--seed", default=11, type=int)
    parser.add_argument("--ollama", metavar="LOCAL_MODEL", help="optional model already installed locally")
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    if args.benchmark and args.ollama:
        parser.error("The reproducibility benchmark uses the offline planner only")
    out = benchmark() if args.benchmark else audit(args.seed, args.scenario,
                                                  local_model(args.ollama) if args.ollama else None)
    json.dump(out, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
