#!/usr/bin/env python3
"""Cross-chain audit for Transit Finance's public cross-chain quote API (read-only).

Endpoint: GET https://aggserver.transit.finance/v3/cross/swap  (bridge = LIFI | CCTP | ...).
For each route and size it records Transit's net amount out and all-in cost (bps of the input),
plus same-moment public quotes from LI.FI, Across, deBridge DLN and Relay for the same token
pair, chain pair and input amount. It also scans which of Transit's 19 listed bridges answer.
Nothing is signed or sent. Raw responses are saved untouched (gzip JSONL).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

from lens_common import EVM_DUMMY, NATIVE0, RawLog, http_json, rel_bps, to_beijing, utc_now
import audit_swaps as sw

CROSS = "https://aggserver.transit.finance/v3/cross/swap"
COMMON = "https://aggserver.transit.finance/v3/cross/common/list"
LIFI = "https://li.quest/v1/quote"
ACROSS = "https://app.across.to/api/suggested-fees"
DLN = "https://dln.debridge.finance/v1.0/dln/order/quote"
RELAY = "https://api.relay.link/quote"

# name -> (chainId, USDC address, USDC decimals, WETH address or None)
NET = {
    "Ethereum": (1, "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", 6, "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"),
    "Arbitrum": (42161, "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", 6, "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1"),
    "Base": (8453, "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", 6, "0x4200000000000000000000000000000000000006"),
    "Optimism": (10, "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", 6, "0x4200000000000000000000000000000000000006"),
    "Polygon": (137, "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", 6, None),
    "Avalanche": (43114, "0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E", 6, None),
    "Linea": (59144, "0x176211869cA2b568f2A7D4EE941E073a821EE1ff", 6, "0xe5D7C2a44FfDDf6b295A15c148167daaAf5Cf34f"),
    "BNB Chain": (56, "0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", 18, None),
}
USDC_ROUTES = [("Ethereum", "Arbitrum"), ("Ethereum", "Base"), ("Ethereum", "Optimism"), ("Ethereum", "Polygon"),
               ("Ethereum", "Avalanche"), ("Ethereum", "Linea"), ("Ethereum", "BNB Chain"), ("Arbitrum", "Base"),
               ("Base", "Arbitrum"), ("BNB Chain", "Arbitrum"), ("BNB Chain", "Base"), ("Polygon", "Base"),
               ("Arbitrum", "Ethereum"), ("Base", "Ethereum"), ("Optimism", "Base"), ("Avalanche", "Base"),
               ("Linea", "Ethereum")]
COMPETITOR_ROUTES = {("Ethereum", "Arbitrum"), ("Ethereum", "Base"), ("Ethereum", "Optimism"), ("Ethereum", "Polygon"),
                     ("Ethereum", "BNB Chain"), ("Arbitrum", "Base"), ("Base", "Arbitrum"), ("BNB Chain", "Arbitrum"),
                     ("Base", "Ethereum"), ("Polygon", "Base")}
NATIVE_ROUTES = [("Ethereum", "Arbitrum"), ("Ethereum", "Base"), ("Ethereum", "Optimism"), ("Base", "Arbitrum")]
SIZES_USD = [100, 1_000, 10_000, 50_000]
ALL_BRIDGES = ["METAPATH", "CBRIDGE", "CCTP", "LINEABRIDGE", "LIFI", "Orbiter", "Meson", "Owlto", "ButterSwap", "Across",
               "Relay", "MySonic", "USDT0", "OpenUSDT", "Omni", "Changelly", "HifiSwap", "SwapKit", "deBridge"]


# ---------- pure helpers (unit-tested) ----------
def parse_transit_cross(payload: dict | None, dec_out: int) -> dict:
    """Pull the numbers we need out of a /v3/cross/swap response."""
    if not payload or payload.get("result") != 0 or not payload.get("data"):
        return {"ok": False, "code": (payload or {}).get("result"), "message": (payload or {}).get("message")}
    d = payload["data"]
    return {"ok": True, "out": int(d["amountOut"]) / 10 ** dec_out, "bridge": d.get("exchange"),
            "fee_field": d.get("fee"), "relayer_fee": d.get("relayerFee"), "fee_rate_field": d.get("feeRate"),
            "router": d.get("router")}


def lifi_parse(p: dict | None, dec_out: int) -> tuple[float | None, str | None]:
    try:
        return int(p["estimate"]["toAmount"]) / 10 ** dec_out, p.get("tool")
    except (TypeError, KeyError, ValueError):
        return None, None


def across_parse(p: dict | None, amount_raw: int, dec_out: int) -> float | None:
    try:
        if p.get("isAmountTooLow"):
            return None
        return (amount_raw - int(p["totalRelayFee"]["total"])) / 10 ** dec_out
    except (TypeError, KeyError, ValueError, AttributeError):
        return None


def dln_parse(p: dict | None, dec_out: int) -> float | None:
    try:
        return int(p["estimation"]["dstChainTokenOut"]["recommendedAmount"]) / 10 ** dec_out
    except (TypeError, KeyError, ValueError):
        return None


def relay_parse(p: dict | None, dec_out: int) -> float | None:
    try:
        return int(p["details"]["currencyOut"]["amount"]) / 10 ** dec_out
    except (TypeError, KeyError, ValueError):
        return None


def cost_bps(amount_in: float, amount_out: float | None) -> float | None:
    return None if amount_out is None else (1 - amount_out / amount_in) * 1e4


# ---------- network ----------
def transit_cross(bridge, src, dst, t0, d0, t1, d1, raw_in, log, meta):
    params = {"fromChainID": NET[src][0], "toChainID": NET[dst][0], "token0": t0, "token1": t1, "bridge": bridge,
              "decimal0": d0, "decimal1": d1, "amountIn": str(raw_in), "to": EVM_DUMMY, "issuer": EVM_DUMMY, "channel": "web"}
    p, err, at = http_json(CROSS, params, log=log, tag="transit-cross", meta=dict(meta, bridge=bridge), retries=1)
    r = parse_transit_cross(p, d1)
    r["at"] = at
    if err and not r.get("message"):
        r["message"] = err
    return r


def competitors(src, dst, t0, d0, t1, d1, raw_in, log, meta, want: bool, across_pair=None):
    out: dict = {}
    if not want:
        return out
    cs, cd = NET[src][0], NET[dst][0]
    p, err, at = http_json(LIFI, {"fromChain": cs, "toChain": cd, "fromToken": t0, "toToken": t1, "fromAmount": str(raw_in),
                                  "fromAddress": EVM_DUMMY}, log=log, tag="lifi-public", meta=meta, retries=1)
    o, tool = lifi_parse(p, d1)
    out["lifi"] = dict(out=o, tool=tool, at=at, err=None if o else (err or (p or {}).get("message", "no route")))
    if across_pair:
        a0, a1 = across_pair
        p, err, at = http_json(ACROSS, {"inputToken": a0, "outputToken": a1, "originChainId": cs, "destinationChainId": cd,
                                        "amount": str(raw_in)}, log=log, tag="across", meta=meta, retries=1)
        o = across_parse(p, raw_in, d1)
        out["across"] = dict(out=o, at=at, err=None if o else (err or (p or {}).get("message") or "amount too low / no route"))
    p, err, at = http_json(DLN, {"srcChainId": cs, "srcChainTokenIn": t0, "srcChainTokenInAmount": str(raw_in), "dstChainId": cd,
                                 "dstChainTokenOut": t1, "prependOperatingExpenses": "false"}, log=log, tag="dln", meta=meta, retries=1)
    o = dln_parse(p, d1)
    out["dln"] = dict(out=o, at=at, err=None if o else (err or (p or {}).get("errorMessage") or "no route"))
    p, err, at = http_json(RELAY, None, method="POST", body={"user": EVM_DUMMY, "originChainId": cs, "destinationChainId": cd,
                           "originCurrency": t0, "destinationCurrency": t1, "amount": str(raw_in), "tradeType": "EXACT_INPUT"},
                           log=log, tag="relay", meta=meta, retries=1)
    o = relay_parse(p, d1)
    out["relay"] = dict(out=o, at=at, err=None if o else (err or (p or {}).get("message") or "no route"))
    return out


def run_route(src, dst, asset, bridges, sizes, eth_price, log, sleep) -> list[dict]:
    rows = []
    s_id, s_usdc, s_dec, s_weth = NET[src]
    d_id, d_usdc, d_dec, d_weth = NET[dst]
    for usd in sizes:
        if asset == "USDC":
            t0, d0, t1, d1 = s_usdc, s_dec, d_usdc, d_dec
            amount_in = float(usd)
            across_pair = (s_usdc, d_usdc) if s_id in (1, 42161, 8453, 10, 137) and d_id in (1, 42161, 8453, 10, 137) else None
        else:  # native ETH -> native ETH
            t0 = t1 = NATIVE0
            d0 = d1 = 18
            amount_in = float(f"{usd / eth_price:.6g}")
            across_pair = (s_weth, d_weth) if s_weth and d_weth else None
        raw_in = int(round(amount_in * 10 ** d0))
        meta = {"route": f"{src}->{dst}", "asset": asset, "size_usd": usd}
        comps = competitors(src, dst, t0, d0, t1, d1, raw_in, log, meta, (src, dst) in COMPETITOR_ROUTES or asset == "ETH", across_pair)
        for br in bridges:
            r = transit_cross(br, src, dst, t0, d0, t1, d1, raw_in, log, meta)
            row = dict(kind="bridge", route=f"{src}->{dst}", src=src, dst=dst, asset=asset, size_usd=usd,
                       amount_in=amount_in, bridge=br, fetched_at_utc=r["at"], fetched_beijing=to_beijing(r["at"]))
            if not r["ok"]:
                row.update(error=f"{r.get('code')}: {r.get('message')}")
            else:
                row.update(transit_out=r["out"], transit_cost_bps=cost_bps(amount_in, r["out"]),
                           transit_fee_field=r["fee_field"], transit_relayer_fee=r["relayer_fee"], transit_router=r["router"])
                best_n, best_o = None, None
                for cn, cv in comps.items():
                    row[f"{cn}_out"] = cv["out"]
                    row[f"{cn}_cost_bps"] = cost_bps(amount_in, cv["out"])
                    row[f"{cn}_err"] = cv["err"]
                    if cn == "lifi":
                        row["lifi_tool"] = cv["tool"]
                    if cv["out"] and (best_o is None or cv["out"] > best_o):
                        best_n, best_o = cn, cv["out"]
                row["best_public_name"], row["best_public_out"] = best_n, best_o
                row["transit_vs_best_public_bps"] = rel_bps(r["out"], best_o)
                if comps.get("lifi", {}).get("out"):
                    row["transit_vs_lifi_public_bps"] = rel_bps(r["out"], comps["lifi"]["out"])
            rows.append(row)
            time.sleep(sleep)
        time.sleep(sleep)
    return rows


def scan_bridges(log, sleep) -> list[dict]:
    """Which of Transit's 19 listed bridges answer for a few representative routes at ~$1,000?"""
    refs = [("Ethereum", "Arbitrum", "USDC"), ("Ethereum", "Arbitrum", "ETH"), ("BNB Chain", "Arbitrum", "USDC"),
            ("Ethereum", "BNB Chain", "USDC"), ("Base", "Polygon", "USDC")]
    rows = []
    for src, dst, asset in refs:
        s, d = NET[src], NET[dst]
        if asset == "USDC":
            t0, d0, t1, d1, amt = s[1], s[2], d[1], d[2], 1000.0
        else:
            t0 = t1 = NATIVE0
            d0 = d1 = 18
            amt = 0.5
        for br in ALL_BRIDGES:
            r = transit_cross(br, src, dst, t0, d0, t1, d1, int(amt * 10 ** d0), log, {"route": f"{src}->{dst}", "asset": asset, "scan": True})
            rows.append(dict(kind="bridge_scan", route=f"{src}->{dst}", asset=asset, bridge=br, ok=r["ok"],
                             out=r.get("out"), amount_in=amt, message=None if r["ok"] else f"{r.get('code')}: {r.get('message')}",
                             fetched_at_utc=r["at"]))
            time.sleep(sleep)
    return rows


def summarize(rows: list[dict], scan: list[dict]) -> dict:
    ok = [r for r in rows if "transit_out" in r]
    bad = [r for r in rows if "transit_out" not in r]
    def med(xs):
        xs = sorted(xs)
        return xs[len(xs) // 2] if xs else None
    by_bridge = {}
    for br in sorted({r["bridge"] for r in rows}):
        sub = [r for r in ok if r["bridge"] == br]
        by_bridge[br] = dict(n_ok=len(sub), n_failed=sum(1 for r in bad if r["bridge"] == br),
                             n_unsupported=sum(1 for r in bad if r["bridge"] == br and "unsupported" in str(r.get("error")).lower()),
                             cost_bps_min=min((r["transit_cost_bps"] for r in sub), default=None),
                             cost_bps_median=med([r["transit_cost_bps"] for r in sub]),
                             cost_bps_max=max((r["transit_cost_bps"] for r in sub), default=None))
    cmp_ok = [r for r in ok if r.get("transit_vs_best_public_bps") is not None]
    lifi_cmp = [r["transit_vs_lifi_public_bps"] for r in ok if r["bridge"] == "LIFI" and r.get("transit_vs_lifi_public_bps") is not None]
    scan_ok = {}
    for r in scan:
        scan_ok.setdefault(r["bridge"], []).append(r["ok"])
    return dict(
        n_routes=len({(r["route"], r["asset"]) for r in ok}), n_quotes_ok=len(ok), n_quotes_failed=len(bad),
        by_bridge=by_bridge, n_compared=len(cmp_ok),
        transit_vs_best_public_bps_median=med([r["transit_vs_best_public_bps"] for r in cmp_ok]),
        transit_lifi_vs_lifi_public_bps_median=med(lifi_cmp), transit_lifi_vs_lifi_public_bps_min=min(lifi_cmp, default=None),
        transit_lifi_vs_lifi_public_bps_max=max(lifi_cmp, default=None),
        bridges_answering_in_scan={b: f"{sum(v)}/{len(v)}" for b, v in scan_ok.items()},
        failures=[{k: r.get(k) for k in ("route", "asset", "bridge", "size_usd", "error")} for r in bad][:60],
    )


COLS = ["route", "asset", "bridge", "size_usd", "amount_in", "transit_out", "transit_cost_bps", "transit_fee_field",
        "transit_relayer_fee", "lifi_out", "lifi_cost_bps", "lifi_tool", "across_out", "across_cost_bps", "dln_out", "dln_cost_bps",
        "relay_out", "relay_cost_bps", "best_public_name", "best_public_out", "transit_vs_best_public_bps",
        "transit_vs_lifi_public_bps", "fetched_at_utc", "fetched_beijing", "error"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sizes", default=",".join(str(s) for s in SIZES_USD))
    ap.add_argument("--out", default="data/bridges")
    ap.add_argument("--sleep", type=float, default=0.3)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--no-scan", action="store_true")
    a = ap.parse_args(argv)
    sizes = [int(float(s)) for s in a.sizes.split(",")]
    log = RawLog()
    started = utc_now()
    # ETH reference price from Transit's own pre-fee quote (Ethereum, 1 ETH -> USDC)
    cfg = sw.CHAINS["Ethereum"]
    q0, err, _ = sw.transit_quote(cfg, cfg["native"], cfg["stable"], 10 ** 18, log, "probe", {"role": "eth-reference-price"})
    if q0 is None:
        raise SystemExit(f"ETH price probe failed: {err}")
    eth_price = q0.gross_out / q0.amount_in
    jobs = [(s, d, "USDC", ["LIFI", "CCTP", "CBRIDGE", "Across"]) for s, d in USDC_ROUTES]
    jobs += [(s, d, "ETH", ["LIFI"]) for s, d in NATIVE_ROUTES]
    with ThreadPoolExecutor(a.workers) as ex:
        parts = list(ex.map(lambda j: run_route(j[0], j[1], j[2], j[3], sizes, eth_price, log, a.sleep), jobs))
    rows = [r for p in parts for r in p]
    scan = [] if a.no_scan else scan_bridges(log, a.sleep)
    finished = utc_now()
    summ = summarize(rows, scan)
    summ.update(started_utc=started, finished_utc=finished, started_beijing=to_beijing(started), finished_beijing=to_beijing(finished),
                sizes_usd=sizes, eth_reference_price=eth_price, raw_requests=len(log.rows))
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out + ".json", "w") as f:
        json.dump({"summary": summ, "rows": rows, "bridge_scan": scan}, f, indent=1)
    with open(a.out + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    if scan:
        with open(a.out + "_scan.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(scan[0].keys()))
            w.writeheader()
            w.writerows(scan)
    log.save_gz(a.out + "_raw.jsonl.gz")
    print(json.dumps(summ, indent=1)[:6000])
    return 0 if summ["n_quotes_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
