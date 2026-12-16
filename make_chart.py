#!/usr/bin/env python3
"""Render a share-ready PNG from a transit_fee_lens JSON output."""
import json, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src))
rows = [r for r in d["rows"] if r["pair"] == "SOL-USDC@SOL"]
fig, ax = plt.subplots(figsize=(10, 5.6), dpi=150)
fig.patch.set_facecolor("#0d1117"); ax.set_facecolor("#0d1117")
x = [f"{r['amount_in']:g} SOL" for r in rows]
gross = [r["gross_out"] for r in rows]
fee = [r["fee_in_quote"] for r in rows]
bars = ax.bar(x, fee, color="#14F195")
for b, f, g in zip(bars, fee, gross):
    ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{f:,.4f} USDC\n({f/g*100:.2f}% of {g:,.2f})",
            ha="center", va="bottom", color="white", fontsize=9)
ax.set_yscale("log")
ax.set_ylabel("Transit fee per swap (USDC, log scale)", color="white")
ax.set_title("What Transit's 0.3% aggregation fee costs on a SOL->USDC swap\n"
             f"live quotes from Transit's public API, {d['fetched_beijing']} UTC+8 (read-only, no trade)",
             color="white", fontsize=11)
ax.tick_params(colors="white")
for s in ax.spines.values(): s.set_color("#30363d")
ax.set_ylim(min(fee) / 3, max(fee) * 6)
fig.text(0.99, 0.01, "data: aggserver.transit.finance | chart: Kaymue", ha="right", color="#8b949e", fontsize=8)
fig.tight_layout(); fig.savefig(dst, facecolor=fig.get_facecolor())
print("saved", dst)
