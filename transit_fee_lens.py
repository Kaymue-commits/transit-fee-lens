#!/usr/bin/env python3
"""transit-fee-lens: read-only probe of Transit Finance's public quote API.

It never signs or sends a transaction. It asks Transit's aggregator for quotes
(free, no key) and turns them into a fee / price-impact table so a trader can see
what the 0.3% base aggregation fee means in coins and dollars for a given size.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta

TRANSIT_URL = "https://aggserver.transit.finance/v3/transit/swap"
JUP_URL = "https://lite-api.jup.ag/swap/v1/quote"
UA = "Mozilla/5.0 (transit-fee-lens; read-only research)"
# Dummy read-only recipient; quotes never become transactions.
DUMMY = {
    "SOL": "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM",
    "EVM": "0x000000000000000000000000000000000000dEaD",
}

PAIRS = {
    # name: (chain flag, token_in, dec_in, token_out, dec_out, in_symbol, out_symbol)
    "SOL-USDC@SOL": ("SOL", "So11111111111111111111111111111111111111112", 9,
                     "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", 6, "SOL", "USDC"),
    "BNB-USDT@BSC": ("BSC", "0x0000000000000000000000000000000000000000", 18,
                     "0x55d398326f99059ff775485246999027b3197955", 18, "BNB", "USDT"),
    "ETH-USDC@ETH": ("ETH", "0x0000000000000000000000000000000000000000", 18,
                     "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", 6, "ETH", "USDC"),
    "ETH-USDC@ARB": ("ARB", "0x0000000000000000000000000000000000000000", 18,
                     "0xaf88d065e77c8cc2239327c5edb3a432268e5831", 6, "ETH", "USDC"),
}


@dataclass
class Quote:
    pair: str
    chain: str
    amount_in: float
    used_amount_in: float
    fee_rate: float
    amount_out: float
    amount_out_min: float
    impact: float | None
    dex_sources: int
    request_id: str
    fetched_at_utc: str
    fee_side: str = "input"          # "input" (deducted before routing) or "output" (deducted from proceeds)
    fee_out_token: float = 0.0       # fee amount when fee_side == "output", in output-token units
    candidates: str = ""             # router candidates Transit compared, e.g. "Jupiter:53.58|Transit:53.57"
    chosen: str = ""                 # candidate with the best quote
    route_in_ratio: float | None = None   # sum(route leg amountIn) / amountIn, read from dexs[] or simulate.routes[]
    n_channels: int = 0              # parallel route legs actually used (dexs[] or simulate routes[])
    dex_names: str = ""              # venues named in the response ("|"-joined), may be empty on some chains
    hops: int = 0                    # longest path length (tokens - 1) among route legs, when exposed

    @property
    def fee_in_token(self) -> float:
        if self.fee_side == "output":
            return self.fee_out_token / self.amount_out * self.amount_in if self.amount_out else 0.0
        return self.amount_in - self.used_amount_in

    @property
    def effective_price(self) -> float:
        return self.amount_out / self.amount_in if self.amount_in else 0.0

    @property
    def fee_in_quote(self) -> float:
        """Fee value in output-token units."""
        if self.fee_side == "output":
            return self.fee_out_token
        if not self.used_amount_in:
            return 0.0
        return self.fee_in_token * (self.amount_out / self.used_amount_in)

    @property
    def gross_out(self) -> float:
        """Output before Transit's fee (what the route itself produced)."""
        return self.amount_out + self.fee_in_quote

    @property
    def effective_fee_rate(self) -> float:
        return self.fee_in_quote / self.gross_out if self.gross_out else 0.0


def _get(url: str, params: dict, timeout: float = 20.0) -> dict:
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def route_info(d: dict, raw_in: int) -> tuple[int, str, int, float | None]:
    """Return (n_channels, dex_names, hops, route_in_ratio) from either dexs[] or simulate.routes[]."""
    names: list[str] = []
    hops = 0
    legs_in = 0
    n = 0
    dexs = d.get("dexs") or []
    for x in dexs:
        n += 1
        ex = x.get("exchange")
        if isinstance(ex, list):
            names += [str(e.get("dexName")) for e in ex if isinstance(e, dict) and e.get("dexName")]
        elif isinstance(ex, str) and ex:
            names.append(ex)
        bp = x.get("bestPath") or []
        hops = max(hops, max(len(bp) - 1, 1) if bp else 1)
        try:
            legs_in += int(x.get("amountIn") or 0)
        except (TypeError, ValueError):
            pass
    if not dexs:
        try:
            routes = (((d.get("simulate") or {}).get("data") or {}).get("data") or {}).get("routes") or []
        except AttributeError:
            routes = []
        for r in routes:
            n += 1
            pa = r.get("path_array") or []
            hops = max(hops, max(len(pa) - 1, 1) if pa else 1)
            for pinfo in (r.get("pool_info_map") or {}).values():
                if pinfo.get("pair_type"):
                    names.append(str(pinfo["pair_type"]))
            try:
                legs_in += int(r.get("amount_in") or 0)
            except (TypeError, ValueError):
                pass
    ratio = (legs_in / raw_in) if (legs_in and raw_in) else None
    seen: list[str] = []
    for nm in names:
        if nm not in seen:
            seen.append(nm)
    return n, "|".join(seen), hops, ratio


def parse_transit(pair: str, payload: dict, dec_in: int, dec_out: int, amount_in: float,
                  fetched_at: str, chain: str | None = None) -> Quote:
    if payload.get("result") != 0 or not payload.get("data"):
        raise ValueError(f"Transit error for {pair}: {payload.get('message')}")
    d = payload["data"]
    dexs = d.get("dexs") or []
    try:
        impact = float(d.get("impact")) if d.get("impact") not in (None, "") else None
    except (TypeError, ValueError):
        impact = None
    used = int(d["usedAmountIn"])
    raw_in = int(d.get("amountIn") or used)
    fee_raw = int(d.get("fee") or 0)
    fee_side = "input" if used < raw_in else "output"
    amounts = d.get("amounts") or []
    cands = "|".join(f"{a.get('exchange')}:{int(a.get('amountOut', 0)) / 10 ** dec_out:.6g}" for a in amounts)
    chosen = ""
    if amounts:
        best = max(amounts, key=lambda a: int(a.get("amountOut", 0)))
        chosen = str(best.get("exchange"))
    n_ch, dex_names, hops, ratio = route_info(d, raw_in)
    return Quote(
        route_in_ratio=ratio, n_channels=n_ch, dex_names=dex_names, hops=hops,
        fee_side=fee_side,
        fee_out_token=(fee_raw / 10 ** dec_out) if fee_side == "output" else 0.0,
        candidates=cands,
        chosen=chosen,
        pair=pair,
        chain=chain or (PAIRS[pair][0] if pair in PAIRS else "?"),
        amount_in=amount_in,
        used_amount_in=used / 10 ** dec_in,
        fee_rate=float(d.get("feeRate", 0)),
        amount_out=int(d["totalAmountOut"]) / 10 ** dec_out,
        amount_out_min=int(d.get("totalAmountOutMin") or 0) / 10 ** dec_out,
        impact=impact,
        dex_sources=len(dexs),
        request_id=str(d.get("requestId", "")),
        fetched_at_utc=fetched_at,
    )


def transit_quote(pair: str, amount_in: float, slippage_bps: int = 100) -> Quote:
    chain, t_in, dec_in, t_out, dec_out, _, _ = PAIRS[pair]
    who = DUMMY["SOL"] if chain == "SOL" else DUMMY["EVM"]
    params = {
        "chain": chain, "token0": t_in, "token1": t_out, "decimal0": dec_in, "decimal1": dec_out,
        "amountIn": str(int(round(amount_in * 10 ** dec_in))), "impact": slippage_bps, "part": 10,
        "amountOutMin": 0, "to": who, "issuer": who, "channel": "web",
    }
    fetched = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return parse_transit(pair, _get(TRANSIT_URL, params), dec_in, dec_out, amount_in, fetched)


def jupiter_reference(amount_sol: float) -> float | None:
    """Fee-free routing reference for SOL->USDC (Jupiter lite API). Optional context only."""
    _, t_in, dec_in, t_out, dec_out, _, _ = PAIRS["SOL-USDC@SOL"]
    try:
        j = _get(JUP_URL, {"inputMint": t_in, "outputMint": t_out,
                           "amount": str(int(amount_sol * 10 ** dec_in)), "slippageBps": 50})
        return int(j["outAmount"]) / 10 ** dec_out
    except Exception:
        return None


def to_markdown(rows: list[Quote]) -> str:
    out = ["| pair | size in | listed fee | measured fee | fee charged on | fee value | expected out | min out @slippage | price impact | best router |",
           "|---|---:|---:|---:|---|---:|---:|---:|---:|---|"]
    for q in rows:
        sym_in, sym_out = PAIRS[q.pair][5], PAIRS[q.pair][6]
        imp = "n/a" if q.impact is None else f"{q.impact*100:.4f}%"
        out.append(f"| {q.pair} | {q.amount_in:g} {sym_in} | {q.fee_rate*100:.2f}% | {q.effective_fee_rate*100:.3f}% | {q.fee_side} | "
                   f"{q.fee_in_quote:,.4f} {sym_out} | {q.amount_out:,.4f} {sym_out} | {q.amount_out_min:,.4f} {sym_out} | {imp} | {q.chosen or '-'} |")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pairs", default="SOL-USDC@SOL", help="comma list: " + ",".join(PAIRS))
    ap.add_argument("--sizes", default="0.1,1,10,100", help="comma list of input sizes (in input token)")
    ap.add_argument("--slippage-bps", type=int, default=100)
    ap.add_argument("--jupiter-ref", action="store_true", help="add a fee-free routing reference for SOL-USDC")
    ap.add_argument("--out", default="out_quotes", help="file prefix for .csv/.json/.md")
    ap.add_argument("--sleep", type=float, default=0.6)
    a = ap.parse_args(argv)

    rows: list[Quote] = []
    errors: list[str] = []
    for pair in [p.strip() for p in a.pairs.split(",") if p.strip()]:
        for s in [float(x) for x in a.sizes.split(",")]:
            try:
                rows.append(transit_quote(pair, s, a.slippage_bps))
            except Exception as e:  # keep going, report at end
                errors.append(f"{pair} {s}: {e}")
            time.sleep(a.sleep)

    refs = {}
    if a.jupiter_ref:
        for q in rows:
            if q.pair == "SOL-USDC@SOL":
                refs[q.amount_in] = jupiter_reference(q.amount_in)

    md = to_markdown(rows)
    bj = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    header = f"Source: {TRANSIT_URL} (public quote API, read-only). Fetched {bj} Beijing time (UTC+8).\n\n"
    with open(a.out + ".md", "w") as f:
        f.write(header + md + "\n")
        if refs:
            f.write("\nReference (Jupiter lite API, fee-free route, SOL->USDC):\n\n| size | Jupiter out | Transit out | diff |\n|---:|---:|---:|---:|\n")
            for q in rows:
                if q.pair == "SOL-USDC@SOL" and refs.get(q.amount_in):
                    r = refs[q.amount_in]
                    f.write(f"| {q.amount_in:g} SOL | {r:,.4f} | {q.amount_out:,.4f} | {(q.amount_out/r-1)*100:+.3f}% |\n")
    with open(a.out + ".json", "w") as f:
        json.dump({"fetched_beijing": bj, "rows": [asdict(q) | {"fee_in_token": q.fee_in_token, "fee_in_quote": q.fee_in_quote, "effective_fee_rate": q.effective_fee_rate, "gross_out": q.gross_out} for q in rows],
                   "jupiter_ref": {str(k): v for k, v in refs.items()}, "errors": errors}, f, indent=2)
    with open(a.out + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pair", "chain", "amount_in", "used_amount_in", "fee_rate", "fee_in_token", "fee_in_quote", "amount_out", "amount_out_min", "impact", "fee_side", "effective_fee_rate", "chosen", "candidates", "fetched_at_utc"])
        for q in rows:
            w.writerow([q.pair, q.chain, q.amount_in, q.used_amount_in, q.fee_rate, q.fee_in_token, q.fee_in_quote, q.amount_out, q.amount_out_min, q.impact, q.fee_side, q.effective_fee_rate, q.chosen, q.candidates, q.fetched_at_utc])
    print(header + md)
    if errors:
        print("\nErrors:\n" + "\n".join(errors), file=sys.stderr)
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
