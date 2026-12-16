#!/usr/bin/env python3
"""Print the markdown tables used in README.md from a saved run: python make_tables.py data/run_20261217"""
import json
import os
import statistics as st
import sys

run = sys.argv[1] if len(sys.argv) > 1 else "data/run_20261217"
S = json.load(open(os.path.join(run, "swaps.json")))
B = json.load(open(os.path.join(run, "bridges.json")))
sizes = S["summary"]["sizes_usd"]
rows = [r for r in S["rows"] if "net_out" in r]
chains = []
for r in rows:
    if r["chain"] not in chains:
        chains.append(r["chain"])
sell = {(r["chain"], r["size_usd"]): r for r in rows if r["direction"] == "SELL"}
buy = {(r["chain"], r["size_usd"]): r for r in rows if r["direction"] == "BUY"}


def fmt(v, d=1):
    return "n/a" if v is None else (f"{v:,.{d}f}")


def sz(x):
    return f"${x:,}"


out = []
out.append("### A. All-in cost of a SELL (native token to stablecoin), bps\n")
out.append("| chain | pair | fee measured (bps) | " + " | ".join(sz(x) for x in sizes) + " |")
out.append("|---|---|---:|" + "---:|" * len(sizes))
for c in chains:
    fees = [r["fee_effective_bps"] for r in rows if r["chain"] == c]
    pair = sell[(c, sizes[0])]["pair"]
    out.append(f"| {c} | {pair} | {min(fees):.3f} to {max(fees):.3f} | " + " | ".join(fmt(sell[(c, x)]["all_in_cost_bps"]) for x in sizes) + " |")
out.append("\n### B. Transit pre-fee price vs best same-moment public quote, bps (SELL / BUY)\n")
out.append("| chain | best public source | " + " | ".join(sz(x) for x in sizes) + " |")
out.append("|---|---|" + "---:|" * len(sizes))
for c in chains:
    if sell[(c, sizes[0])].get("transit_gross_vs_best_bps") is None:
        continue
    srcs = sorted({r["best_public_name"] for r in rows if r["chain"] == c and r.get("best_public_name")})
    cells = []
    for x in sizes:
        a, b = sell[(c, x)].get("transit_gross_vs_best_bps"), buy[(c, x)].get("transit_gross_vs_best_bps")
        cells.append(f"{fmt(a)} / {fmt(b)}")
    out.append(f"| {c} | {', '.join(srcs)} | " + " | ".join(cells) + " |")
out.append("\n### C. Cross-chain USDC, Transit all-in cost by bridge (median over routes, bps)\n")
ok = [r for r in B["rows"] if "transit_out" in r]
bs = B["summary"]["sizes_usd"]
out.append("| Transit bridge | routes answering | " + " | ".join(sz(x) for x in bs) + " |")
out.append("|---|---:|" + "---:|" * len(bs))
for br in ["LIFI", "CCTP", "CBRIDGE", "Across"]:
    sub = [r for r in ok if r["bridge"] == br and r["asset"] == "USDC"]
    if not sub:
        continue
    routes = len({r["route"] for r in sub})
    cells = []
    for x in bs:
        v = [r["transit_cost_bps"] for r in sub if r["size_usd"] == x]
        cells.append(f"{st.median(v):.1f} (n={len(v)})" if v else "n/a")
    out.append(f"| {br} | {routes} | " + " | ".join(cells) + " |")
out.append("\n### D. Ethereum to Arbitrum, USDC: Transit vs same-moment public quotes, all-in cost in bps\n")
out.append("| size | Transit LIFI route | Transit CCTP route (relayer fee, USDC) | LI.FI public | deBridge DLN | Relay | Across |")
out.append("|---|---:|---:|---:|---:|---:|---:|")
for x in bs:
    a = next((r for r in ok if r["route"] == "Ethereum->Arbitrum" and r["asset"] == "USDC" and r["bridge"] == "LIFI" and r["size_usd"] == x), None)
    c = next((r for r in ok if r["route"] == "Ethereum->Arbitrum" and r["asset"] == "USDC" and r["bridge"] == "CCTP" and r["size_usd"] == x), None)
    if not a:
        continue
    out.append(f"| {sz(x)} | {a['transit_cost_bps']:.1f} | {c['transit_cost_bps']:.1f} ({float(c['transit_relayer_fee']):.3f}) | {fmt(a.get('lifi_cost_bps'))} | {fmt(a.get('dln_cost_bps'))} | {fmt(a.get('relay_cost_bps'))} | {fmt(a.get('across_cost_bps'))} |")
out.append("\n### E. Which of Transit's 19 listed bridges answered the public cross-chain endpoint (5 reference routes, about $1,000)\n")
scan = B["bridge_scan"]
out.append("| bridge | answered | example error when it did not |")
out.append("|---|---:|---|")
for br in sorted({r["bridge"] for r in scan}, key=lambda b: (-sum(r["ok"] for r in scan if r["bridge"] == b), b)):
    sub = [r for r in scan if r["bridge"] == br]
    err = next((r["message"] for r in sub if not r["ok"]), "")
    out.append(f"| {br} | {sum(r['ok'] for r in sub)}/{len(sub)} | {err if sum(r['ok'] for r in sub) < len(sub) else ''} |")
print("\n".join(out))
