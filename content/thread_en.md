# X thread draft (English) — for @Kaymue's account, NOT posted
# Rules check: tag @TransitFinance, cover 0.3% base fee + multichain swaps/bridging, include Solana content, original.
# Attach: assets/sol_fee_chart.png to tweet 3. Numbers from data/quotes_20261217_0326.md (Transit public API, 2026-12-17 03:27 UTC+8). Refresh with transit_fee_lens.py right before posting.

1/
I don't trust "low fee" claims until I can measure them.
So I pulled live quotes from @TransitFinance's public swap API (read-only, no trade) and checked what its 0.3% base aggregation fee really costs on Solana. 🧵

2/
What Transit is: a multichain trading aggregator — same-chain swaps plus cross-chain transfers/bridging across 31 major chains incl. Bitcoin, Ethereum, BNB Chain and Solana, with limit orders, perps, fiat on-ramp and market data in one app.

3/
The fee, measured. SOL→USDC on Solana:
• 0.1 SOL → fee 0.0161 USDC
• 1 SOL → 0.1613 USDC
• 10 SOL → 1.6133 USDC
• 100 SOL → 16.13 USDC
Every quote: exactly 0.300% — no hidden spread on top. [chart]

4/
Price impact on those Solana quotes was tiny: 0.008%–0.016% from 0.1 to 100 SOL. On Solana, Transit compares routes (its own router vs Jupiter in the response) and returns the better one.

5/
Same 0.3% across chains — I quoted BNB→USDT (BNB Chain), ETH→USDC (Ethereum) and ETH→USDC (Arbitrum) too: 0.300% every time. One mental model for fees, whichever chain you're on.

6/
Practical tip: the "min received" in a quote is your slippage guard. With 1% slippage, 1 SOL quoted 53.62 USDC with a floor of 53.09. Tighten it for majors, loosen it for thin tokens.

7/
When does Transit make sense?
• Moving value between Solana and EVM/BTC without hopping across 3 apps
• Limit orders on Solana/ETH/BSC/Base/Arbitrum/Polygon
• Checking multichain prices in one place before you trade

8/
Want to verify yourself? My tiny read-only script turns Transit quotes into a fee table — no wallet, no keys, no transactions.
Try Transit: https://swap.transit.finance/
@TransitFinance #Solana
