# transit-fee-lens

Read-only probe of Transit Finance's public quote API (`aggserver.transit.finance/v3/transit/swap`). It turns live quotes into a fee, slippage and price-impact table for a set of trade sizes on Solana, BNB Chain, Ethereum and Arbitrum. It never signs or sends a transaction and needs no wallet or key.

```
python3 transit_fee_lens.py --pairs SOL-USDC@SOL,BNB-USDT@BSC --sizes 0.1,1,10,100 --jupiter-ref --out data/run
python3 -m unittest discover -s tests -v
.venv-chart/bin/python make_chart.py data/run.json assets/sol_fee_chart.png
```

Findings (2026-12-17 03:27 UTC+8, data/quotes_20261217_0326.*):
- The measured fee was 0.300% on all 16 quotes (4 pairs × 4 sizes), matching the listed 0.3%.
- The fee is charged on different sides. On Solana it is taken from the output (`usedAmountIn == amountIn`, `fee` in output units). On BSC, ETH and ARB it is taken from the input (`usedAmountIn = 99.7% × amountIn`). The parser handles both.
- On Solana the response lists router candidates (Jupiter and Transit) and returns the best.
- Chain flag for Solana is `SOL`. `issuer` is required.
