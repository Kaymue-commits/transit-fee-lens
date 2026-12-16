# 中文版 X 帖子草稿（如用中文发布，提交时需附下面的英文翻译）——未发布

1/ “低手续费”我要实测才信。我用 @TransitFinance 公开报价接口（只读、不交易）拉了实时报价，看 0.3% 基础聚合费在 Solana 上到底花多少钱。🧵
2/ Transit 是多链交易聚合器：同链兑换 + 跨链转账，支持 31 条主流链（含比特币、以太坊、BNB Chain、Solana），还有限价单、永续、法币买币和行情。
3/ 实测 SOL→USDC：0.1 SOL 费 0.0161 USDC；1 SOL 0.1613；10 SOL 1.6133；100 SOL 16.13。每笔都正好 0.300%。[附图]
4/ 这些 Solana 报价的价格冲击只有 0.008%–0.016%；Transit 会比较自己的路由和 Jupiter，返回更优的那条。
5/ 跨链一致：BNB Chain、以太坊、Arbitrum 上的报价同样是 0.300%。
6/ 小技巧：报价里的“最少收到”就是滑点保护。1% 滑点下 1 SOL 报 53.62 USDC，保底 53.09。
7/ 适合场景：Solana 与 EVM/BTC 之间搬资产不用换 3 个 App；在 Solana/ETH/BSC/Base/Arbitrum/Polygon 挂限价单；交易前一站看多链价格。
8/ 想自己验证？我的只读小脚本把 Transit 报价变成费率表，不需要钱包、私钥，也不发交易。https://swap.transit.finance/ @TransitFinance #Solana
