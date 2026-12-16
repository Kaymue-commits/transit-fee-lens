### A. All-in cost of a SELL (native token to stablecoin), bps

| chain | pair | fee measured (bps) | $100 | $1,000 | $10,000 | $50,000 | $250,000 |
|---|---|---:|---:|---:|---:|---:|---:|
| Solana | SOL->USDC | 30.000 to 30.000 | 28.2 | 27.8 | 27.7 | 28.9 | 29.7 |
| Ethereum | ETH->USDC | 30.000 to 30.000 | 21.3 | 29.5 | 30.9 | 31.2 | 23.7 |
| BNB Chain | BNB->USDT | 30.000 to 30.000 | 30.4 | 30.1 | 29.5 | 30.8 | 27.3 |
| Arbitrum | ETH->USDC | 30.000 to 30.000 | 29.8 | 30.3 | 31.8 | 48.9 | 144.7 |
| Base | ETH->USDC | 30.000 to 30.000 | 31.1 | 33.0 | 41.9 | 66.8 | 76.9 |
| Polygon | POL->USDC | 30.000 to 30.000 | 31.9 | 37.0 | 49.0 | 55.5 | 1,339.8 |
| Optimism | ETH->USDC | 30.000 to 30.000 | 26.5 | 48.1 | 71.9 | 109.2 | 297.0 |
| Avalanche | AVAX->USDC | 30.000 to 30.000 | 79.4 | 132.8 | 637.1 | 2,370.3 | 6,037.6 |
| Linea | ETH->USDC | 30.000 to 30.000 | 107.5 | 970.3 | 8,420.5 | 9,998.7 | 9,999.7 |
| TRON | TRX->USDT | 30.000 to 30.000 | 30.0 | 30.0 | 30.3 | 31.5 | 37.3 |

### B. Transit pre-fee price vs best same-moment public quote, bps (SELL / BUY)

| chain | best public source | $100 | $1,000 | $10,000 | $50,000 | $250,000 |
|---|---|---:|---:|---:|---:|---:|
| Solana | jupiter | 0.3 / -0.2 | -0.7 / -0.8 | 0.2 / -1.1 | -1.8 / 0.3 | -3.3 / 0.1 |
| Ethereum | kyber, paraswap | 9.1 / -140.5 | -0.1 / -33.0 | -1.2 / -7.6 | -2.2 / -6.8 | -1.6 / -7.6 |
| BNB Chain | kyber, paraswap | -0.4 / -2.8 | -1.0 / -2.4 | -0.4 / -3.6 | -5.0 / -16.9 | -0.9 / -200.9 |
| Arbitrum | kyber, paraswap | -2.4 / -4.5 | -1.5 / -5.0 | -12.2 / -8.3 | -28.4 / -26.4 | -114.1 / -106.4 |
| Base | kyber, paraswap | -1.5 / 133.1 | -4.4 / 96.2 | -12.3 / -12.6 | -36.3 / -18.7 | -44.4 / -20.1 |
| Polygon | kyber, paraswap | -1.5 / -0.3 | -2.9 / -0.0 | -5.8 / -4.6 | -5.6 / -5.5 | -1,218.7 / -553.5 |
| Optimism | kyber, paraswap | -3.0 / -3.2 | -20.1 / -10.9 | -24.3 / -10.1 | -55.2 / -29.4 | -139.4 / -200.1 |
| Avalanche | kyber, paraswap | -52.4 / -11.2 | -105.7 / -65.1 | -608.6 / -572.4 | -2,342.7 / -2,314.3 | -6,020.6 / -6,006.2 |
| Linea | kyber | -104.9 / -44.7 | -960.6 / -649.2 | -8,225.6 / -9,967.0 | -9,996.8 / -9,991.8 | -9,997.4 / -9,997.4 |

### C. Cross-chain USDC, Transit all-in cost by bridge (median over routes, bps)

| Transit bridge | routes answering | $100 | $1,000 | $10,000 | $50,000 |
|---|---:|---:|---:|---:|---:|
| LIFI | 17 | 56.4 (n=17) | 56.0 (n=17) | 55.2 (n=17) | 55.0 (n=16) |
| CCTP | 14 | 37.0 (n=14) | 31.7 (n=14) | 31.1 (n=14) | 31.0 (n=14) |
| CBRIDGE | 1 | 30.0 (n=1) | 30.0 (n=1) | 30.0 (n=1) | n/a |
| Across | 7 | 61.5 (n=7) | 61.0 (n=7) | 61.0 (n=7) | 61.0 (n=6) |

### D. Ethereum to Arbitrum, USDC: Transit vs same-moment public quotes, all-in cost in bps

| size | Transit LIFI route | Transit CCTP route (relayer fee, USDC) | LI.FI public | deBridge DLN | Relay | Across |
|---|---:|---:|---:|---:|---:|---:|
| $100 | 56.4 | 37.5 (0.075) | 26.5 | 27.4 | 3.2 | 1.5 |
| $1,000 | 56.0 | 31.6 (0.165) | 25.0 | 9.9 | 1.2 | 1.0 |
| $10,000 | 55.0 | 31.1 (1.062) | 25.0 | 8.3 | 1.0 | 1.0 |
| $50,000 | 54.9 | 31.0 (5.051) | 25.0 | 8.3 | 1.0 | 1.0 |

### E. Which of Transit's 19 listed bridges answered the public cross-chain endpoint (5 reference routes, about $1,000)

| bridge | answered | example error when it did not |
|---|---:|---|
| LIFI | 5/5 |  |
| CCTP | 2/5 | 4101: unsupported token:0x0000000000000000000000000000000000000000 |
| Across | 1/5 | 4101: unsupported chain:1 |
| CBRIDGE | 1/5 | 4100: unsupported trade |
| ButterSwap | 0/5 | 5000: Internal error |
| Changelly | 0/5 | 4103: Invalid bridge:Changelly |
| HifiSwap | 0/5 | 4103: Invalid bridge:HifiSwap |
| LINEABRIDGE | 0/5 | 4101: unsupported chain:42161 |
| METAPATH | 0/5 | 5000: Internal error |
| Meson | 0/5 | 4101: unsupported chain:1 |
| MySonic | 0/5 | 4103: unsupported chain:1 |
| Omni | 0/5 | 4103: Invalid bridge:Omni |
| OpenUSDT | 0/5 | 4103: unsupported chain:1 |
| Orbiter | 0/5 | 4101: unsupported token:0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48 |
| Owlto | 0/5 | 5000: Internal error |
| Relay | 0/5 | 5000: Internal error |
| SwapKit | 0/5 | 4103: Invalid bridge:SwapKit |
| USDT0 | 0/5 | 4101: unsupported chain:1 |
| deBridge | 0/5 | 4103: Invalid bridge:deBridge |
