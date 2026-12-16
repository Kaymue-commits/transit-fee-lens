# X thread draft: top-3 attempt (NOT posted)

Status: draft only. Nothing here has been posted. Account for posting: @KaymueAquarius. Data: run of 2026-12-17 04:32-04:44 Beijing time (UTC+8), repo data/run_20261217/.
Counts are X-weighted (a URL counts as 23). Every number below comes from data/run_20261217/*.json; see the README tables.

Suggested use: post as a reply thread under the already-submitted tweet https://x.com/KaymueAquarius/status/2133286063493845136, or as a new thread and then use Edit Submission on Superteam Earn to point at tweet 1.

## Tweet 1/5 (241 chars)
Attach: /workspace/quant-bounty/superteam-bounties/transit-fee-lens/assets/01_multichain_fee_audit.png

~~~
I audited @TransitFinance with live public quotes only: no wallet, nothing signed.

0.300% base fee: confirmed on 100/100 swap quotes across 10 chains (SOL, ETH, BNB, ARB, Base, POL, OP, AVAX, Linea, TRON).

Data + code below #TransitFinance
~~~

## Tweet 2/5 (258 chars)
Attach: /workspace/quant-bounty/superteam-bounties/transit-fee-lens/assets/02_size_scaling_curve.png

~~~
Size test, $100 to $250k.

On SOL/ETH/BNB/ARB/Base/POL the median all-in cost of a sell is 30.1 bps at $100, 31.4 at $10k, 40.0 at $50k, 53.3 at $250k (0.3% fee included).

Thin chains differ: Avalanche $1k = 133 bps, Linea 970. Check depth before sizing up.
~~~

## Tweet 3/5 (247 chars)
Attach: /workspace/quant-bounty/superteam-bounties/transit-fee-lens/assets/03_crosschain_bridge_audit.png

~~~
Bridges, $1,000 USDC, 14-17 routes:

Transit CCTP route: 31.7 bps median
Transit LI.FI route: 56.0
Same-moment public quotes: LI.FI 25.0, deBridge 9.8, Relay 1.2, Across 1.0 (no Transit fee in those).

Where CCTP is offered it is 24.3 bps cheaper.
~~~

## Tweet 4/5 (279 chars)
Attach: no image

~~~
Transit bundles Swap, Bridge, Limit Orders, Perpetuals and Market across 31 chains (Bitcoin, Ethereum, BNB Chain, Solana, Arbitrum, Base, Polygon...).

Scope here: quote API answered on 10 chains; 4 of 19 listed bridges answered; Solana/TRON bridging 0/54 probes. #TransitFinance
~~~

## Tweet 5/5 (211 chars)
Attach: no image

~~~
Everything is open: raw API responses, CSVs, charts, 16 tests.

Rerun it yourself in one go (steps in README):
https://github.com/Kaymue-commits/transit-fee-lens

Quotes only, snapshot of 2026-12-17. Thanks @TransitFinance #TransitFinance
~~~
