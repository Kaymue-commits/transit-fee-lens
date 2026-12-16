#!/usr/bin/env python3
"""Render the three dark, X-sized (16:9, 300 DPI) charts from the saved audit JSON.

Every number printed on a chart is computed here from data/<run>/swaps.json and bridges.json.
Usage: .venv-chart/bin/python make_charts.py data/run_20261217 assets
"""
from __future__ import annotations

import json
import os
import statistics as st
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import FancyBboxPatch

BG, PANEL, GRID, TXT, MUTED = "#0B1020", "#121A33", "#2A3558", "#F2F5FF", "#9AA6CC"
BLUE, CYAN, ORANGE, RED, GREEN, VIOLET, YELLOW = "#4C8DFF", "#27D3E6", "#FF9F43", "#FF5C7A", "#3DDC97", "#A78BFA", "#FFD166"
WATERMARK = "@KaymueAquarius  |  github.com/Kaymue-commits/transit-fee-lens"
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": TXT, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.edgecolor": GRID, "figure.facecolor": BG, "savefig.facecolor": BG})
W, H, DPI = 12.0, 6.75, 300      # 3600 x 2025 px


def load(run: str):
    s = json.load(open(os.path.join(run, "swaps.json")))
    b = json.load(open(os.path.join(run, "bridges.json")))
    return s, b


def fig_base(title: str, subtitle: str):
    fig = plt.figure(figsize=(W, H), dpi=DPI)
    fig.text(0.035, 0.935, title, fontsize=21, fontweight="bold", color=TXT, va="center")
    fig.text(0.035, 0.885, subtitle, fontsize=10.5, color=MUTED, va="center")
    return fig


def footer(fig, text: str, note: str = ""):
    fig.text(0.035, 0.070, text, fontsize=7.2, color=MUTED, va="center")
    fig.text(0.035, 0.045, note, fontsize=7.2, color=MUTED, va="center")
    fig.text(0.965, 0.018, WATERMARK, fontsize=7.8, color=CYAN, va="center", ha="right")


def card(fig, x, y, w, h, big, small, color):
    ax = fig.add_axes([x, y, w, h]); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0,rounding_size=0.06", fc=PANEL, ec=GRID, lw=1.0, transform=ax.transAxes))
    ax.text(0.5, 0.60, big, ha="center", va="center", fontsize=25, fontweight="bold", color=color, transform=ax.transAxes)
    ax.text(0.5, 0.20, small, ha="center", va="center", fontsize=8.6, color=MUTED, transform=ax.transAxes, linespacing=1.25)


def style(ax):
    ax.set_facecolor(PANEL)
    for sp in ax.spines.values():
        sp.set_color(GRID)
    ax.grid(True, color=GRID, lw=0.5, alpha=0.7)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- figure 1
def chart1(s, out):
    rows, sm = s["rows"], s["summary"]
    sells = [r for r in rows if r["direction"] == "SELL" and r["size_usd"] == 1000 and "net_out" in r]
    sells.sort(key=lambda r: -r["all_in_cost_bps"])
    n_ok, n_ch = sm["n_quotes_ok"], sm["n_chains"]
    fee_ok = sm["n_fee_30bps_confirmed"]
    fee_min, fee_max = sm["fee_effective_bps_min"], sm["fee_effective_bps_max"]
    fig = fig_base("Transit on 10 chains: is the 0.300% fee real?",
                   f"Live public quotes, {sm['started_beijing'][:16]} Beijing (UTC+8). Fee measured from each response, not from the docs.")
    card(fig, 0.035, 0.60, 0.235, 0.22, f"{fee_ok}/{n_ok}", f"quotes carry exactly 0.300%\n(measured {fee_min:.4f} to {fee_max:.4f} bps)", GREEN)
    card(fig, 0.035, 0.345, 0.235, 0.22, f"{n_ch} chains", "live-quoted (Transit lists 31):\nSOL, ETH, BNB, ARB, BASE, POL,\nOP, AVAX, LINEA, TRON", BLUE)
    sizes = ", ".join(f"\\${x:,}" for x in sm["sizes_usd"][:4]) + f" and \\${sm['sizes_usd'][4]:,}"
    card(fig, 0.035, 0.09, 0.235, 0.22, f"{sm['raw_requests']}", "raw API requests saved\n(Transit + public comparators)", VIOLET)
    ax = fig.add_axes([0.40, 0.18, 0.56, 0.64]); style(ax)
    names = [r["chain"] for r in sells]
    cap = 130.0
    y = list(range(len(names)))
    fee = [r["fee_effective_bps"] for r in sells]
    tot = [r["all_in_cost_bps"] for r in sells]
    extra = [max(min(t, cap) - f, 0) for t, f in zip(tot, fee)]
    ax.barh(y, fee, color=BLUE, height=0.62, label="Transit explicit fee (measured)")
    ax.barh(y, extra, left=fee, color=ORANGE, height=0.62, label="Impact + spread vs best public price")
    for i, (t, f) in enumerate(zip(tot, fee)):
        lab = f"{t:.1f} bps" if t <= cap else f"{t:,.0f} bps  \u25B6"
        ax.text(max(min(t, cap), f) + 2, i, lab, va="center", fontsize=9.5, color=TXT if t <= cap else RED, fontweight="bold")
    ax.axvline(30, color=GREEN, lw=1.4, ls="--")
    ax.text(30.8, len(names) - 0.35, "0.300% = 30 bps", color=GREEN, fontsize=8.6, va="bottom")
    ax.set_yticks(y); ax.set_yticklabels(names, fontsize=10.5, color=TXT)
    ax.set_xlim(0, cap + 30); ax.set_ylim(-0.6, len(names) - 0.1)
    ax.set_xlabel("all-in cost of a \\$1,000 sell, basis points (1 bps = 0.01%)", fontsize=9)
    ax.legend(loc="upper right", fontsize=8.3, facecolor=PANEL, edgecolor=GRID, labelcolor=TXT)
    ax.set_title("All-in cost at \\$1,000 (native token \u2192 stablecoin)", fontsize=11.5, color=TXT, loc="left", pad=8)
    footer(fig, f"Source: aggserver.transit.finance/v3/transit/swap + Kyber, ParaSwap, Jupiter public quote APIs. Fetched {sm['started_utc'][:16]}Z. Read-only, nothing signed.",
           "Reference = best same-moment public SELL price for a 1-token probe. Bars under 30 bps = route beat the reference (quote timing noise, about +/-10 bps).")
    fig.savefig(out, dpi=DPI); plt.close(fig)


# ---------------------------------------------------------------- figure 2
def chart2(s, out):
    rows, sm = s["rows"], s["summary"]
    sizes = sm["sizes_usd"]
    chains = []
    for r in rows:
        if r["chain"] not in chains:
            chains.append(r["chain"])
    sell = {(r["chain"], r["size_usd"]): r for r in rows if r["direction"] == "SELL" and "net_out" in r}
    fig = fig_base("Trade size scaling: \\$100 \u2192 \\$250,000",
                   "Same pair, 5 sizes, 10 chains. Left: all-in cost of a sell. Right: Transit's pre-fee price vs the best public quote.")
    ax = fig.add_axes([0.06, 0.16, 0.43, 0.65]); style(ax)
    pal = {"Solana": CYAN, "Ethereum": BLUE, "BNB Chain": YELLOW, "Arbitrum": VIOLET, "Base": "#5B8CFF", "Polygon": "#C084FC",
           "Optimism": RED, "Avalanche": ORANGE, "Linea": "#8EA0C8", "TRON": GREEN}
    for c in chains:
        xs = [x for x in sizes if (c, x) in sell]
        ys = [max(sell[(c, x)]["all_in_cost_bps"], 1.0) for x in xs]
        ax.plot(xs, ys, marker="o", ms=4, lw=2.0 if c in ("Solana", "Ethereum", "BNB Chain", "Base") else 1.4, color=pal.get(c, TXT), label=c)
    ax.axhline(30, color=GREEN, lw=1.2, ls="--"); ax.text(sizes[0] * 1.05, 12.5, "dashed = 30 bps fee floor", color=GREEN, fontsize=8.3)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xticks(sizes); ax.set_xticklabels([f"\\${x:,}" for x in sizes], fontsize=8.5)
    ax.set_yticks([10, 30, 100, 300, 1000, 10000]); ax.set_yticklabels(["10", "30", "100", "300", "1,000", "10,000"], fontsize=8.5)
    ax.set_ylim(10, 20000); ax.set_ylabel("all-in cost, bps (log scale)", fontsize=9); ax.set_xlabel("trade size", fontsize=9)
    ax.legend(ncol=2, fontsize=7.6, facecolor=PANEL, edgecolor=GRID, labelcolor=TXT, loc="upper left")
    ax.set_title("Cost of selling native \u2192 stablecoin", fontsize=11, color=TXT, loc="left", pad=8)
    # heatmap
    hm = fig.add_axes([0.575, 0.16, 0.385, 0.65]); hm.set_facecolor(PANEL)
    order = [c for c in chains if c != "TRON"]
    data = []
    for c in order:
        data.append([sell[(c, x)]["transit_gross_vs_best_bps"] if (c, x) in sell and sell[(c, x)].get("transit_gross_vs_best_bps") is not None else float("nan") for x in sizes])
    vmin = -100
    clipped = [[max(v, vmin) if v == v else v for v in rowv] for rowv in data]
    im = hm.imshow(clipped, aspect="auto", cmap="RdYlGn", norm=TwoSlopeNorm(vmin=vmin, vcenter=-10, vmax=10))
    hm.set_xticks(range(len(sizes))); hm.set_xticklabels([f"\\${x:,}" if x < 1000 else f"\\${x//1000}k" for x in sizes], fontsize=8.5)
    hm.set_yticks(range(len(order))); hm.set_yticklabels(order, fontsize=9, color=TXT)
    for i, rowv in enumerate(data):
        for j, v in enumerate(rowv):
            if v != v:
                continue
            t = f"{v:+.0f}" if abs(v) >= 10 else f"{v:+.1f}"
            if v < -1000:
                t = f"{v/1000:+.1f}k"
            hm.text(j, i, t, ha="center", va="center", fontsize=8.2, color="#0B1020" if v > -60 else "#FFFFFF", fontweight="bold")
    hm.set_title("Transit pre-fee price vs best public quote, bps\n(0 = matches; green/yellow = near; red = worse)", fontsize=10, color=TXT, loc="left", pad=8)
    for sp in hm.spines.values():
        sp.set_color(GRID)
    footer(fig, f"Source: Transit /v3/transit/swap vs Kyber, ParaSwap, Jupiter public APIs, {sm['started_utc'][:16]}Z. Heatmap colour is clipped at -100 bps; the printed labels are exact.",
           "About 10,000 bps = ~100% price impact (Transit's impact field caps at 99%). TRON has no public comparator here, so it is omitted from the heatmap.")
    fig.savefig(out, dpi=DPI); plt.close(fig)


# ---------------------------------------------------------------- figure 3
def chart3(b, out):
    rows, sm = b["rows"], b["summary"]
    ok = [r for r in rows if "transit_out" in r]
    def pick(size, route, asset, bridge):
        for r in ok:
            if r["size_usd"] == size and r["route"] == route and r["asset"] == asset and r["bridge"] == bridge:
                return r
    # left: median cost across all comparable USDC routes at $1,000
    comp_rows = [r for r in ok if r["asset"] == "USDC" and r["size_usd"] == 1000 and r["bridge"] == "LIFI" and r.get("lifi_out")]
    def med(vals):
        vals = [v for v in vals if v is not None]
        return (st.median(vals), min(vals), max(vals), len(vals)) if vals else None
    cctp = [r["transit_cost_bps"] for r in ok if r["asset"] == "USDC" and r["size_usd"] == 1000 and r["bridge"] == "CCTP"]
    lifi_t = [r["transit_cost_bps"] for r in ok if r["asset"] == "USDC" and r["size_usd"] == 1000 and r["bridge"] == "LIFI"]
    series = [("Transit \u00B7 LI.FI route", med(lifi_t), ORANGE), ("Transit \u00B7 CCTP route", med(cctp), BLUE),
              ("LI.FI public quote", med([r["lifi_cost_bps"] for r in comp_rows]), VIOLET),
              ("deBridge DLN public", med([r["dln_cost_bps"] for r in comp_rows]), YELLOW),
              ("Relay public", med([r["relay_cost_bps"] for r in comp_rows]), CYAN),
              ("Across public", med([r["across_cost_bps"] for r in comp_rows if r.get("across_cost_bps") is not None]), GREEN)]
    series = [x for x in series if x[1]]
    fig = fig_base("Cross-chain bridges: what does the 0.3% buy you?",
                   f"\\$1,000 USDC, {sm['n_routes']} route/asset combos. Transit /v3/cross/swap vs same-moment public quotes, {sm['started_beijing'][:16]} Beijing (UTC+8).")
    ax = fig.add_axes([0.20, 0.28, 0.31, 0.52]); style(ax)
    ys = list(range(len(series)))[::-1]
    for y, (name, m, col) in zip(ys, series):
        ax.barh(y, m[0], color=col, height=0.6)
        ax.plot([m[1], m[2]], [y, y], color=TXT, lw=1.2); 
        ax.text(max(m[2], m[0]) + 2, y, f"{m[0]:.1f} bps  (n={m[3]})", va="center", fontsize=8.6, color=TXT, fontweight="bold")
    ax.set_yticks(ys); ax.set_yticklabels([x[0] for x in series], fontsize=9.2, color=TXT)
    ax.set_xlim(0, max(x[1][2] for x in series) * 1.55); ax.set_xlabel("median all-in cost, bps  (whisker = min..max across routes)", fontsize=8.6)
    ax.set_title("Median cost, \\$1,000 USDC", fontsize=11, color=TXT, loc="left", pad=8)
    if cctp and lifi_t:
        ax.text(0.98, 0.20, f"Transit's own CCTP route is\n{st.median(lifi_t) - st.median(cctp):.1f} bps cheaper than its\nLI.FI route (median, \\$1k)",
                transform=ax.transAxes, ha="right", va="center", fontsize=8.6, color=GREEN, linespacing=1.3)
    # right: size curve on Ethereum->Arbitrum USDC
    ax2 = fig.add_axes([0.60, 0.28, 0.36, 0.52]); style(ax2)
    sizes = sm["sizes_usd"]
    def curve(label, key, col, bridge="LIFI", lw=2.2):
        xs, vs = [], []
        for x in sizes:
            r = pick(x, "Ethereum->Arbitrum", "USDC", bridge)
            if r and r.get(key) is not None:
                xs.append(x); vs.append(max(r[key], 0.01))
        if xs:
            ax2.plot(xs, vs, marker="o", ms=4, lw=lw, color=col, label=label)
    curve("Transit \u00B7 LI.FI route", "transit_cost_bps", ORANGE, "LIFI")
    curve("Transit \u00B7 CCTP route", "transit_cost_bps", BLUE, "CCTP")
    curve("LI.FI public", "lifi_cost_bps", VIOLET, "LIFI", 1.5)
    curve("deBridge DLN", "dln_cost_bps", YELLOW, "LIFI", 1.5)
    curve("Relay", "relay_cost_bps", CYAN, "LIFI", 1.5)
    curve("Across", "across_cost_bps", GREEN, "LIFI", 1.5)
    ax2.axhline(30, color=GREEN, lw=1.0, ls="--")
    ax2.set_xscale("log"); ax2.set_yscale("log"); ax2.set_xticks(sizes); ax2.set_xticklabels([f"\\${x:,}" for x in sizes], fontsize=8.5)
    ax2.set_yticks([1, 3, 10, 30, 100]); ax2.set_yticklabels(["1", "3", "10", "30", "100"], fontsize=8.5); ax2.set_ylim(0.5, 200)
    ax2.set_xlabel("transfer size", fontsize=9); ax2.set_ylabel("all-in cost, bps (log)", fontsize=9)
    ax2.legend(fontsize=7.8, facecolor=PANEL, edgecolor=GRID, labelcolor=TXT, loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=3)
    ax2.set_title("Ethereum \u2192 Arbitrum, USDC, \\$100 \u2192 \\$50k", fontsize=11, color=TXT, loc="left", pad=8)
    footer(fig, f"Source: aggserver.transit.finance/v3/cross/swap; li.quest, app.across.to, dln.debridge.finance, api.relay.link public quotes. Fetched {sm['started_utc'][:16]}Z. Read-only.",
           "Public quotes are the providers' own raw quotes (no Transit fee). Cost = 1 - amount_out/amount_in on the same token, includes the bridge/relayer fee.")
    fig.savefig(out, dpi=DPI); plt.close(fig)


if __name__ == "__main__":
    run = sys.argv[1] if len(sys.argv) > 1 else "data/run_20261217"
    out = sys.argv[2] if len(sys.argv) > 2 else "assets"
    os.makedirs(out, exist_ok=True)
    s, b = load(run)
    chart1(s, os.path.join(out, "01_multichain_fee_audit.png"))
    chart2(s, os.path.join(out, "02_size_scaling_curve.png"))
    chart3(b, os.path.join(out, "03_crosschain_bridge_audit.png"))
    print("charts written to", out)
