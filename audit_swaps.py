#!/usr/bin/env python3
"""Multi-chain swap audit for Transit Finance's public quote API (read-only).

For every chain and trade size ($100 ... $250,000) it records, from live responses only:
  * Transit's reported fee rate and the fee actually embedded in the quote (0.300% check),
  * route legs / venues, reported price impact,
  * net amount out and all-in cost in bps against a Transit pre-fee reference price,
  * same-moment public quotes from Kyber / ParaSwap (EVM) and Jupiter (Solana) for comparison.
Raw responses are saved untouched (gzip JSONL). No wallet, no key, no transaction.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import transit_fee_lens as tfl
from lens_common import (EVM_DUMMY, SOL_DUMMY, TRON_DUMMY, NATIVE0, NATIVE_E, RawLog, http_json, rel_bps,
                         to_beijing, utc_now)

TRANSIT = "https://aggserver.transit.finance/v3/transit/swap"
KYBER = "https://aggregator-api.kyberswap.com/{slug}/api/v1/routes"
PARASWAP = "https://api.paraswap.io/prices"
JUP = "https://lite-api.jup.ag/swap/v1/quote"

SIZES_USD = [100, 1_000, 10_000, 50_000, 250_000]

# key: display name; flag: Transit "chain" parameter; tokens: (address, decimals, symbol)
CHAINS: dict[str, dict] = {
    "Solana": dict(flag="SOL", native=("So11111111111111111111111111111111111111112", 9, "SOL"),
                   stable=("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", 6, "USDC"), dummy=SOL_DUMMY, jup=True, probe=1),
    "Ethereum": dict(flag="ETH", native=(NATIVE0, 18, "ETH"), stable=("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", 6, "USDC"),
                     dummy=EVM_DUMMY, kyber="ethereum", ps=1, probe=1),
    "BNB Chain": dict(flag="BSC", native=(NATIVE0, 18, "BNB"), stable=("0x55d398326f99059ff775485246999027b3197955", 18, "USDT"),
                      dummy=EVM_DUMMY, kyber="bsc", ps=56, probe=1),
    "Arbitrum": dict(flag="ARB", native=(NATIVE0, 18, "ETH"), stable=("0xaf88d065e77c8cc2239327c5edb3a432268e5831", 6, "USDC"),
                     dummy=EVM_DUMMY, kyber="arbitrum", ps=42161, probe=1),
    "Base": dict(flag="BASE", native=(NATIVE0, 18, "ETH"), stable=("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", 6, "USDC"),
                 dummy=EVM_DUMMY, kyber="base", ps=8453, probe=1),
    "Polygon": dict(flag="MATIC", native=(NATIVE0, 18, "POL"), stable=("0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", 6, "USDC"),
                    dummy=EVM_DUMMY, kyber="polygon", ps=137, probe=1000),
    "Optimism": dict(flag="OP", native=(NATIVE0, 18, "ETH"), stable=("0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", 6, "USDC"),
                     dummy=EVM_DUMMY, kyber="optimism", ps=10, probe=1),
    "Avalanche": dict(flag="AVAX", native=(NATIVE0, 18, "AVAX"), stable=("0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E", 6, "USDC"),
                      dummy=EVM_DUMMY, kyber="avalanche", ps=43114, probe=1),
    "Linea": dict(flag="LINEA", native=(NATIVE0, 18, "ETH"), stable=("0x176211869cA2b568f2A7D4EE941E073a821EE1ff", 6, "USDC"),
                  dummy=EVM_DUMMY, kyber="linea", ps=59144, probe=1),
    "TRON": dict(flag="TRON", native=(TRON_DUMMY, 6, "TRX"), stable=("TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", 6, "USDT"),
                 dummy=TRON_DUMMY, probe=1000),
}


# ---------- pure helpers (unit-tested) ----------
def pick_amount(usd: float, price: float, decimals: int) -> int:
    """Raw integer amount of a native token worth ~usd at price (stable per native)."""
    tokens = usd / price
    sig = float(f"{tokens:.6g}")          # keep 6 significant digits so quotes are readable/repeatable
    return int(round(sig * 10 ** decimals))


def kyber_out(payload: dict | None) -> tuple[int | None, float | None]:
    try:
        rs = payload["data"]["routeSummary"]
        return int(rs["amountOut"]), float(rs.get("gasUsd") or 0)
    except (TypeError, KeyError, ValueError):
        return None, None


def paraswap_out(payload: dict | None) -> tuple[int | None, float | None]:
    try:
        pr = payload["priceRoute"]
        return int(pr["destAmount"]), float(pr.get("gasCostUSD") or 0)
    except (TypeError, KeyError, ValueError):
        return None, None


def jupiter_out(payload: dict | None) -> tuple[int | None, float | None]:
    try:
        return int(payload["outAmount"]), None
    except (TypeError, KeyError, ValueError):
        return None, None


def fee_adjust(q) -> tuple[float, float, float | None, bool]:
    """Return (gross_out, fee_effective_bps, fee_embedded_bps, inferred_from_route).

    Some chains (TRON) report fee=0 / feeRate=0 yet route only 99.7% of the input; in that case the fee is
    inferred from the routed leg and flagged, never silently assumed."""
    gross = q.gross_out
    eff = q.effective_fee_rate * 1e4
    emb = (1 - q.route_in_ratio) * 1e4 if q.route_in_ratio else None
    inferred = bool(emb is not None and emb > 1 and eff < 1)
    if inferred:
        gross = q.amount_out / q.route_in_ratio
        eff = emb
    return gross, eff, emb, inferred


def all_in_cost_bps(net_value_usd: float, notional_usd: float) -> float:
    return (1.0 - net_value_usd / notional_usd) * 1e4


# ---------- network ----------
def transit_quote(cfg: dict, t_in: tuple, t_out: tuple, raw_amount: int, log: RawLog, tag: str, meta: dict,
                  slippage_bps: int = 100):
    params = {"chain": cfg["flag"], "token0": t_in[0], "token1": t_out[0], "decimal0": t_in[1], "decimal1": t_out[1],
              "amountIn": str(raw_amount), "impact": slippage_bps, "part": 10, "amountOutMin": 0,
              "to": cfg["dummy"], "issuer": cfg["dummy"], "channel": "web"}
    payload, err, at = http_json(TRANSIT, params, log=log, tag=tag, meta=meta)
    if err or not payload or payload.get("result") != 0:
        return None, (err or (payload or {}).get("message") or "no payload"), at
    q = tfl.parse_transit(f"{cfg['flag']}", payload, t_in[1], t_out[1], raw_amount / 10 ** t_in[1], at, chain=cfg["flag"])
    return q, None, at


def competitor_quotes(cfg: dict, t_in: tuple, t_out: tuple, raw_amount: int, log: RawLog, meta: dict) -> dict:
    res: dict = {}
    dec_out = t_out[1]
    is_native = t_in[0] == NATIVE0
    if cfg.get("kyber"):
        tin = NATIVE_E if is_native else t_in[0]
        tout = NATIVE_E if t_out[0] == NATIVE0 else t_out[0]
        p, err, at = http_json(KYBER.format(slug=cfg["kyber"]), {"tokenIn": tin, "tokenOut": tout, "amountIn": str(raw_amount)},
                               log=log, tag="kyber", meta=meta, retries=1)
        out, gas = kyber_out(p)
        res["kyber"] = dict(out=None if out is None else out / 10 ** dec_out, gas_usd=gas, at=at, err=None if out else (err or (p or {}).get("message", "no route")))
    if cfg.get("ps"):
        tin = NATIVE_E if is_native else t_in[0]
        tout = NATIVE_E if t_out[0] == NATIVE0 else t_out[0]
        p, err, at = http_json(PARASWAP, {"srcToken": tin, "destToken": tout, "amount": str(raw_amount), "srcDecimals": t_in[1],
                                          "destDecimals": dec_out, "network": cfg["ps"], "side": "SELL"},
                               log=log, tag="paraswap", meta=meta, retries=1)
        out, gas = paraswap_out(p)
        res["paraswap"] = dict(out=None if out is None else out / 10 ** dec_out, gas_usd=gas, at=at, err=None if out else (err or (p or {}).get("error", "no route")))
    if cfg.get("jup"):
        p, err, at = http_json(JUP, {"inputMint": t_in[0], "outputMint": t_out[0], "amount": str(raw_amount), "slippageBps": 50},
                               log=log, tag="jupiter", meta=meta, retries=1)
        out, _ = jupiter_out(p)
        res["jupiter"] = dict(out=None if out is None else out / 10 ** dec_out, gas_usd=None, at=at, err=None if out else (err or "no route"))
    return res


def run_chain(name: str, cfg: dict, sizes: list[int], log: RawLog, sleep: float) -> list[dict]:
    rows: list[dict] = []
    nat, stb = cfg["native"], cfg["stable"]
    # 1) reference price: Transit pre-fee price of a small SELL probe (stable per native)
    probe_amt = int(cfg["probe"] * 10 ** nat[1])
    q0, err, at0 = transit_quote(cfg, nat, stb, probe_amt, log, "probe", {"chain": name, "role": "reference-price"})
    if q0 is None:
        return [dict(chain=name, error=f"probe failed: {err}", kind="swap")]
    g0, _, _, _ = fee_adjust(q0)
    transit_probe_price = g0 / q0.amount_in         # stable per native, pre-fee, Transit's own
    comps0 = competitor_quotes(cfg, nat, stb, probe_amt, log, {"chain": name, "role": "reference-price"})
    pub = [(v["out"] / (probe_amt / 10 ** nat[1]), k) for k, v in comps0.items() if v["out"]]
    if pub:      # independent reference: best same-moment public SELL price (bid) for a 1-native-unit probe
        price, ref_src = max(pub)
    else:        # TRON has no public comparator in this audit: fall back to Transit's own pre-fee probe price
        price, ref_src = transit_probe_price, "transit-probe"
    for direction in ("SELL", "BUY"):
        t_in, t_out = (nat, stb) if direction == "SELL" else (stb, nat)
        for usd in sizes:
            raw = pick_amount(usd, price, nat[1]) if direction == "SELL" else int(usd * 10 ** stb[1])
            amount_in = raw / 10 ** t_in[1]
            notional = amount_in * price if direction == "SELL" else float(usd)
            meta = {"chain": name, "direction": direction, "size_usd": usd}
            q, err, at = transit_quote(cfg, t_in, t_out, raw, log, "transit", meta)
            row = dict(kind="swap", chain=name, flag=cfg["flag"], direction=direction, pair=f"{t_in[2]}->{t_out[2]}",
                       size_usd=usd, notional_usd=round(notional, 2), amount_in=amount_in,
                       reference_price=price, reference_source=ref_src, fetched_at_utc=at, fetched_beijing=to_beijing(at))
            if q is None:
                row.update(error=err)
                rows.append(row)
                time.sleep(sleep)
                continue
            net = q.amount_out
            gross_out, fee_eff_bps, emb_bps, inferred = fee_adjust(q)
            ref_out = (notional / price) if direction == "BUY" else notional      # in output-token units: BUY -> native; SELL -> stable
            # for SELL the output is stable (USD), for BUY the output is native: convert to USD for cost
            net_usd = net if direction == "SELL" else net * price
            row.update(
                fee_rate_reported=q.fee_rate, fee_side=("input (inferred)" if inferred else q.fee_side),
                fee_embedded_bps=emb_bps, fee_inferred_from_route=inferred,
                fee_effective_bps=fee_eff_bps,
                impact_bps=(q.impact * 1e4) if q.impact is not None else None,
                n_channels=q.n_channels, dex_names=q.dex_names, hops=q.hops, candidates=q.candidates, best_candidate=q.chosen,
                gross_out=gross_out, net_out=net, net_out_min=q.amount_out_min,
                all_in_cost_bps=all_in_cost_bps(net_usd, notional),
                request_id=q.request_id,
            )
            comps = competitor_quotes(cfg, t_in, t_out, raw, log, meta)
            best_name, best_out = None, None
            for cn, cv in comps.items():
                row[f"{cn}_out"] = cv["out"]
                row[f"{cn}_gas_usd"] = cv["gas_usd"]
                row[f"{cn}_err"] = cv["err"]
                row[f"{cn}_at_utc"] = cv["at"]
                if cv["out"] and (best_out is None or cv["out"] > best_out):
                    best_name, best_out = cn, cv["out"]
            row["best_public_name"] = best_name
            row["best_public_out"] = best_out
            row["transit_net_vs_best_bps"] = rel_bps(net, best_out)
            row["transit_gross_vs_best_bps"] = rel_bps(gross_out, best_out)
            rows.append(row)
            time.sleep(sleep)
    return rows


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if "net_out" in r]
    bad = [r for r in rows if "net_out" not in r]
    emb = [r["fee_embedded_bps"] for r in ok if r.get("fee_embedded_bps") is not None]
    eff = [r["fee_effective_bps"] for r in ok]
    rep = [r["fee_rate_reported"] for r in ok]
    cmp_ok = [r for r in ok if r.get("transit_gross_vs_best_bps") is not None]
    gross = [r["transit_gross_vs_best_bps"] for r in cmp_ok]
    net = [r["transit_net_vs_best_bps"] for r in cmp_ok]
    return dict(
        chains_with_live_quotes=sorted({r["chain"] for r in ok}),
        n_chains=len({r["chain"] for r in ok}),
        n_quotes_ok=len(ok), n_quotes_failed=len(bad),
        failures=[{k: r.get(k) for k in ("chain", "direction", "size_usd", "error")} for r in bad],
        fee_reported_rate_values=sorted(set(rep)),
        fee_reported_zero_count=sum(1 for x in rep if not x),
        fee_effective_bps_min=min(eff) if eff else None, fee_effective_bps_max=max(eff) if eff else None,
        fee_embedded_bps_min=min(emb) if emb else None, fee_embedded_bps_max=max(emb) if emb else None,
        n_with_embedded_ratio=len(emb),
        n_fee_30bps_confirmed=sum(1 for x in eff if abs(x - 30) <= 0.01),
        n_fee_reported_zero_but_inferred_30bps=sum(1 for r in ok if r.get("fee_inferred_from_route")),
        n_output_side_fee=sum(1 for r in ok if r.get("fee_side") == "output"),
        n_input_side_fee=sum(1 for r in ok if str(r.get("fee_side")).startswith("input")),
        n_compared=len(cmp_ok),
        gross_vs_best_public_bps_median=sorted(gross)[len(gross) // 2] if gross else None,
        gross_vs_best_public_bps_min=min(gross) if gross else None, gross_vs_best_public_bps_max=max(gross) if gross else None,
        net_vs_best_public_bps_median=sorted(net)[len(net) // 2] if net else None,
        net_beats_best_public_count=sum(1 for x in net if x >= 0),
        gross_within_10bps_of_best_public_count=sum(1 for x in gross if x >= -10),
        gross_positive_outlier_count_gt_50bps=sum(1 for x in gross if x > 50),
        gross_beats_or_matches_best_public_count=sum(1 for x in gross if x >= 0),
    )


COLS = ["chain", "flag", "direction", "pair", "size_usd", "notional_usd", "amount_in", "fee_rate_reported", "fee_side",
        "reference_price", "reference_source", "fee_embedded_bps", "fee_inferred_from_route", "fee_effective_bps", "impact_bps", "n_channels", "dex_names", "hops", "gross_out", "net_out",
        "all_in_cost_bps", "kyber_out", "kyber_gas_usd", "paraswap_out", "paraswap_gas_usd", "jupiter_out",
        "best_public_name", "best_public_out", "transit_gross_vs_best_bps", "transit_net_vs_best_bps",
        "candidates", "fetched_at_utc", "fetched_beijing", "request_id", "error"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--chains", default=",".join(CHAINS), help="comma list of: " + ",".join(CHAINS))
    ap.add_argument("--sizes", default=",".join(str(s) for s in SIZES_USD), help="USD sizes")
    ap.add_argument("--out", default="data/swaps", help="output prefix (writes .csv .json _raw.jsonl.gz)")
    ap.add_argument("--sleep", type=float, default=0.25)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    names = [c.strip() for c in a.chains.split(",") if c.strip()]
    sizes = [int(float(s)) for s in a.sizes.split(",")]
    log = RawLog()
    started = utc_now()
    with ThreadPoolExecutor(a.workers) as ex:
        parts = list(ex.map(lambda n: run_chain(n, CHAINS[n], sizes, log, a.sleep), names))
    rows = [r for p in parts for r in p]
    finished = utc_now()
    summ = summarize(rows)
    summ.update(started_utc=started, finished_utc=finished, started_beijing=to_beijing(started), finished_beijing=to_beijing(finished),
                sizes_usd=sizes, raw_requests=len(log.rows))
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out + ".json", "w") as f:
        json.dump({"summary": summ, "rows": rows}, f, indent=1)
    with open(a.out + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    log.save_gz(a.out + "_raw.jsonl.gz")
    print(json.dumps(summ, indent=1))
    return 0 if summ["n_quotes_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
