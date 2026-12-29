from unittest import TestCase, mock
import json
from sentinel import audit, benchmark, generate, local_model, rates


class SentinelTests(TestCase):
    def test_seed_reproducibility(self):
        self.assertEqual(audit(29, "compound"), audit(29, "compound"))
        self.assertNotEqual(generate(29, "clean"), generate(47, "clean"))

    def test_count_preserving_faults(self):
        base, rows = generate(11, "compound")
        self.assertEqual(len(base), len(rows))
        self.assertEqual(200, len(rows))
        self.assertNotEqual(base, rows)
        self.assertEqual(30, rates(rows, "duplicates", "South")["flagged"])
        self.assertEqual(0, rates(rows, "duplicates", "North")["flagged"])

    def test_adaptive_trace(self):
        clean = audit(11, "clean")
        bad = audit(11, "feed-dropout")
        self.assertFalse(any(row["tool"].startswith("slice:") for row in clean["trace"]))
        self.assertEqual(["missingness"], bad["hold_reasons"])
        hit = next(r["result"] for r in bad["trace"] if r["tool"] == "slice:missingness")
        self.assertGreater(hit["South"]["fraction"], 0.1)
        self.assertEqual(0, hit["North"]["flagged"])
        self.assertLess(bad["study"]["current"]["South"]["eligible"], 100)

    def test_early_finish_rejected(self):
        result = audit(11, "compound", lambda *_: {"action": "finish"})
        self.assertEqual("offline-fallback", result["planner"])
        self.assertEqual(4, len(result["hold_reasons"]))

    def test_model_can_reorder_only_valid_actions(self):
        result = audit(11, "compound", lambda state, options: {"action": options[-1]})
        self.assertEqual("local-model", result["planner"])
        self.assertEqual("screen:duplicates", result["trace"][1]["tool"])
        self.assertEqual(audit(11, "compound")["hold_reasons"], result["hold_reasons"])

    def test_invalid_shape_and_server_failure(self):
        for value in ([], {}, {"action": []}, {"action": "screen:missingness", "other": True}):
            self.assertEqual("offline-fallback", audit(11, "clean", lambda *_: value)["planner"])
        unavailable = mock.Mock(side_effect=TimeoutError)
        self.assertEqual("offline-fallback", audit(11, "compound", unavailable)["planner"])
        unavailable.assert_called_once()

    def test_ollama_request_contains_aggregate_state(self):
        with mock.patch("sentinel.urllib.request.build_opener") as build:
            opened = build.return_value.open
            opened.return_value.__enter__.return_value.read.return_value = json.dumps(
                {"message": {"content": '{"action":"screen:missingness"}'}}).encode()
            self.assertEqual({"action": "screen:missingness"},
                             local_model("example")([], ["screen:missingness"]))
            req = opened.call_args.args[0]
            self.assertEqual("http://127.0.0.1:11434/api/chat", req.full_url)
            self.assertEqual(["screen:missingness"], json.loads(req.data)["format"]["properties"]["action"]["enum"])

    def test_benchmark_and_limits(self):
        result = benchmark()
        self.assertEqual(30, result["runs"])
        self.assertEqual({"TP": 25, "TN": 5, "FP": 0, "FN": 0}, result["offline_agent"])
        self.assertEqual({"TP": 0, "TN": 5, "FP": 0, "FN": 25}, result["row_count_baseline"])
        self.assertEqual(30, result["exact_fault_sets"])
        self.assertIsNone(rates([], "coding")["fraction"])
