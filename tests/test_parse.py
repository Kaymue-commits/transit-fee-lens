import json, pathlib, unittest, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import transit_fee_lens as t

FX = pathlib.Path(__file__).parent / "fixtures"

def load(name):
    return json.loads((FX / name).read_text())

class ParseTest(unittest.TestCase):
    def test_output_side_fee(self):
        # live 2026-12-17 SOL->USDC quote: fee deducted from proceeds (usedAmountIn == amountIn)
        q = t.parse_transit("SOL-USDC@SOL", load("transit_sol_usdc_1sol.json"), 9, 6, 1.0, "fx")
        self.assertEqual(q.fee_side, "output")
        self.assertAlmostEqual(q.fee_rate, 0.003)
        self.assertAlmostEqual(q.effective_fee_rate, 0.003, places=4)
        self.assertGreater(q.fee_in_quote, 0)
        self.assertLessEqual(q.amount_out_min, q.amount_out)
        self.assertTrue(q.chosen)

    def test_input_side_fee(self):
        # live 2026-12-17 BNB->USDT quote on BSC: fee deducted before routing
        q = t.parse_transit("BNB-USDT@BSC", load("transit_bnb_usdt_1bnb.json"), 18, 18, 1.0, "fx")
        self.assertEqual(q.fee_side, "input")
        self.assertAlmostEqual(q.fee_in_token, 0.003, places=9)
        self.assertAlmostEqual(q.effective_fee_rate, 0.003, places=6)

    def test_error_payload(self):
        with self.assertRaises(ValueError):
            t.parse_transit("SOL-USDC@SOL", {"result": 4000, "message": "unsupported chain", "data": None}, 9, 6, 1.0, "x")

    def test_markdown(self):
        q = t.parse_transit("SOL-USDC@SOL", load("transit_sol_usdc_1sol.json"), 9, 6, 1.0, "fx")
        md = t.to_markdown([q])
        self.assertIn("0.30%", md)
        self.assertIn("SOL-USDC@SOL", md)

if __name__ == "__main__":
    unittest.main()
