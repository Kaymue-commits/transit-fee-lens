"""Offline tests for the multi-chain audit helpers. Fixtures are real API responses saved on 2026-12-17
(long calldata strings trimmed). Run: python -m pytest -q"""
import glob
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import audit_bridges as ab
import audit_swaps as sw
import transit_fee_lens as tfl

ROOT = pathlib.Path(__file__).resolve().parents[1]
FX = pathlib.Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FX / name).read_text())


def parse(name, chain, din, dout):
    p = load(name)
    amt = int(p["data"]["amountIn"]) / 10 ** din
    return tfl.parse_transit(chain, p, din, dout, amt, "fx", chain=chain)


def test_tron_fee_reported_zero_but_inferred_30bps():
    q = parse("transit_tron_sell_1000.json", "TRON", 6, 6)
    assert q.fee_rate == 0.0                      # API says 0 ...
    assert abs(q.route_in_ratio - 0.997) < 1e-9   # ... but the routed leg gets 99.7% of the input
    gross, eff, emb, inferred = sw.fee_adjust(q)
    assert inferred and abs(eff - 30.0) < 1e-6 and abs(emb - 30.0) < 1e-6
    assert abs(gross * 0.997 - q.amount_out) < 1e-6


def test_ethereum_route_read_from_simulate_block():
    q = parse("transit_eth_sell_10000.json", "ETH", 18, 6)
    assert q.fee_side == "input"
    assert q.n_channels >= 1 and q.hops >= 1      # dexs[] is empty on ETH, legs come from simulate.routes[]
    gross, eff, emb, inferred = sw.fee_adjust(q)
    assert not inferred and abs(eff - 30.0) < 1e-3
    assert abs(emb - 30.0) < 1e-3


def test_solana_fee_is_on_output_side():
    q = parse("transit_sol_sell_1000.json", "SOL", 9, 6)
    assert q.fee_side == "output"
    gross, eff, emb, inferred = sw.fee_adjust(q)
    assert abs(eff - 30.0) < 1e-3 and not inferred
    assert q.dex_names  # Jupiter / other router names are exposed


def test_pick_amount_rounds_to_six_significant_digits():
    raw = sw.pick_amount(10_000, 1352.7135, 18)
    assert raw == int(round(float(f"{10_000 / 1352.7135:.6g}") * 10 ** 18))
    assert sw.pick_amount(100, 0.0573, 6) > 0


def test_public_comparator_parsers():
    assert sw.kyber_out(load("kyber_eth_sell_10000.json"))[0] > 0
    assert sw.paraswap_out(load("paraswap_eth_sell_10000.json"))[0] > 0
    assert sw.jupiter_out(load("jupiter_sol_sell_1000.json"))[0] > 0
    assert sw.kyber_out(None) == (None, None) and sw.paraswap_out({}) == (None, None)


def test_cost_and_relative_bps():
    assert abs(sw.all_in_cost_bps(99.7, 100.0) - 30.0) < 1e-9
    assert abs(ab.cost_bps(1000, 996.835043) - 31.64957) < 1e-6


def test_cctp_cost_is_fee_plus_relayer_fee():
    p = load("transit_cross_cctp_eth_arb_1000.json")
    r = ab.parse_transit_cross(p, 6)
    assert r["ok"]
    paid = 1000 - r["out"]
    assert abs(paid - (float(r["fee_field"]) + float(r["relayer_fee"]))) < 1e-5   # 3.0 USDC fee + relayer fee


def test_lifi_route_fee_field_equals_total_deduction():
    r = ab.parse_transit_cross(load("transit_cross_lifi_eth_arb_1000.json"), 6)
    assert r["ok"] and abs((1000 - r["out"]) - float(r["fee_field"])) < 1e-5


def test_cross_error_payload():
    r = ab.parse_transit_cross({"result": 4101, "message": "unsupported chain:56", "data": None}, 6)
    assert not r["ok"] and r["code"] == 4101


def test_bridge_competitor_parsers():
    out, tool = ab.lifi_parse(load("lifi_public_eth_arb_1000.json"), 6)
    assert out and tool
    assert ab.across_parse(load("across_eth_arb_1000.json"), 1_000_000_000, 6) < 1000
    assert ab.dln_parse(load("dln_eth_arb_1000.json"), 6) < 1000
    assert ab.relay_parse(load("relay_eth_arb_1000.json"), 6) < 1000
    assert ab.relay_parse(None, 6) is None and ab.across_parse({"isAmountTooLow": True}, 1, 6) is None


def test_summaries_on_synthetic_rows():
    rows = [dict(chain="A", net_out=1, fee_rate_reported=0.003, fee_effective_bps=30.0, fee_embedded_bps=30.0, fee_side="input",
                 transit_gross_vs_best_bps=-5.0, transit_net_vs_best_bps=-35.0),
            dict(chain="B", net_out=1, fee_rate_reported=0.0, fee_effective_bps=30.0, fee_embedded_bps=30.0, fee_side="input (inferred)",
                 fee_inferred_from_route=True, transit_gross_vs_best_bps=None, transit_net_vs_best_bps=None),
            dict(chain="C", error="boom")]
    s = sw.summarize(rows)
    assert s["n_quotes_ok"] == 2 and s["n_quotes_failed"] == 1 and s["n_chains"] == 2
    assert s["n_fee_30bps_confirmed"] == 2 and s["n_fee_reported_zero_but_inferred_30bps"] == 1


def test_committed_run_every_quote_has_30bps_fee():
    """Re-check the saved live run: every Transit swap quote must embed a 30.00 bps fee."""
    files = sorted(glob.glob(str(ROOT / "data" / "run_*" / "swaps.json")))
    assert files, "no saved run found"
    data = json.loads(pathlib.Path(files[-1]).read_text())
    rows = [r for r in data["rows"] if "net_out" in r]
    assert len(rows) >= 90
    assert all(abs(r["fee_effective_bps"] - 30.0) < 0.01 for r in rows)
