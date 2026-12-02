"""Summarize a k6 --summary-export JSON into a per-API metrics table.

Usage:
    python scripts/summarize.py results/summary.json
    python scripts/summarize.py results/summary.json --json results/per-api-metrics.json

This proves the per-API P95 / error-rate numbers quoted in the README and the
solution text are directly derivable from the exported summary: k6 records
tagged metrics as distinct keys, e.g. "http_req_duration{api:home}".
"""

from __future__ import annotations

import json
import sys

APIS = ["home", "resources", "demand", "activity", "profile"]


def summarize(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    metrics = data["metrics"]
    rows = []
    for api in APIS:
        dur = metrics.get("http_req_duration{api:%s}" % api, {})
        fail = metrics.get("http_req_failed{api:%s}" % api, {})
        reqs = (fail.get("passes", 0) + fail.get("fails", 0)) or dur.get("count", 0)
        rows.append({
            "api": api,
            "requests": int(reqs),
            "p95_ms": round(float(dur.get("p(95)", 0.0)), 2),
            "error_rate_pct": round(float(fail.get("value", 0.0)) * 100, 4),
        })
    overall = {
        "p95_ms": round(float(metrics["http_req_duration"]["p(95)"]), 2),
        "error_rate_pct": round(float(metrics["http_req_failed"]["value"]) * 100, 4),
        "checks_passes": int(metrics.get("checks", {}).get("passes", 0)),
        "checks_fails": int(metrics.get("checks", {}).get("fails", 0)),
        "iterations": int(metrics.get("iterations", {}).get("count", 0)),
        "http_reqs": int(metrics.get("http_reqs", {}).get("count", 0)),
        "vus_max": int(metrics.get("vus_max", {}).get("max", 0)),
    }
    return {"per_api": rows, "overall": overall}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python scripts/summarize.py <summary.json> [--json out.json]")
        return 2
    result = summarize(argv[1])
    print("| API | requests | p95 (ms) | error rate |")
    print("|-----|---------:|---------:|-----------:|")
    for r in result["per_api"]:
        print("| %s | %d | %.2f | %.2f%% |" % (r["api"], r["requests"], r["p95_ms"], r["error_rate_pct"]))
    o = result["overall"]
    print()
    print("overall P95 = %.2f ms, error rate = %.3f%%, checks = %d/%d, iterations = %d, http_reqs = %d, vus_max = %d" % (
        o["p95_ms"], o["error_rate_pct"], o["checks_passes"], o["checks_passes"] + o["checks_fails"],
        o["iterations"], o["http_reqs"], o["vus_max"]))
    if "--json" in argv:
        out = argv[argv.index("--json") + 1]
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
