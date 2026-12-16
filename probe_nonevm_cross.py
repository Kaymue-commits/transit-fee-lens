#!/usr/bin/env python3
"""Does Transit's public /v3/cross/swap answer for Solana or TRON endpoints? (read-only probe, results saved as JSON)

The endpoint takes integer chain ids. We try the ids other providers use for Solana and TRON, and a few bridges,
and record exactly what comes back. Nothing here is a guess about support: only the saved responses count.
"""
import json
import sys
import time

from lens_common import EVM_DUMMY, SOL_DUMMY, RawLog, http_json, utc_now

CROSS = "https://aggserver.transit.finance/v3/cross/swap"
ETH_USDC = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
SOL_USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TRON_USDT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
ETH_USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"


def main(out: str) -> int:
    log = RawLog()
    results = []
    sol_ids = [792703809, 1151111081099710, 7565164, 101, 501, 900]
    tron_ids = [728126428, 95500, 195]
    for sid in sol_ids:
        for br in ("LIFI", "Relay", "Across", "Meson", "ButterSwap", "Orbiter"):
            p = {"fromChainID": 1, "toChainID": sid, "token0": ETH_USDC, "token1": SOL_USDC, "bridge": br, "decimal0": 6,
                 "decimal1": 6, "amountIn": str(1000 * 10 ** 6), "to": SOL_DUMMY, "issuer": EVM_DUMMY, "channel": "web"}
            r, err, at = http_json(CROSS, p, log=log, tag="probe-solana", retries=0)
            results.append(dict(target="Solana", chain_id_tried=sid, bridge=br, result=(r or {}).get("result"),
                                message=(r or {}).get("message"), error=err, at=at))
            time.sleep(0.15)
    for tid in tron_ids:
        for br in ("LIFI", "Meson", "Orbiter", "USDT0", "OpenUSDT", "ButterSwap"):
            p = {"fromChainID": tid, "toChainID": 1, "token0": TRON_USDT, "token1": ETH_USDT, "bridge": br, "decimal0": 6,
                 "decimal1": 6, "amountIn": str(1000 * 10 ** 6), "to": EVM_DUMMY, "issuer": EVM_DUMMY, "channel": "web"}
            r, err, at = http_json(CROSS, p, log=log, tag="probe-tron", retries=0)
            results.append(dict(target="TRON", chain_id_tried=tid, bridge=br, result=(r or {}).get("result"),
                                message=(r or {}).get("message"), error=err, at=at))
            time.sleep(0.15)
    answered = [r for r in results if r["result"] == 0]
    summary = dict(probed_at_utc=utc_now(), n_probes=len(results), n_answered=len(answered), answered=answered)
    json.dump({"summary": summary, "results": results}, open(out, "w"), indent=1)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "data/nonevm_cross_probe.json"))
