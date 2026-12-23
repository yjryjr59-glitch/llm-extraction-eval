"""Check request fidelity and output handling without a model or network."""

import hashlib
import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import rerun


class RerunTests(unittest.TestCase):
    def setUp(self):
        data = rerun.ROOT / "data"
        self.protocol = json.loads((data / "protocol.json").read_text(encoding="utf-8"))
        drafts = json.loads((data / "drafts.json").read_text(encoding="utf-8"))
        self.requests = list(rerun.plan(self.protocol, drafts))

    def test_original_request_bodies_in_execution_order(self):
        # Fingerprint of the 56 original request bodies, including schema key order.
        bodies = [body for _, body in self.requests]
        self.assertEqual(len(bodies), 56)
        packed = json.dumps(bodies, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(
            hashlib.sha256(packed.encode("utf-8")).hexdigest(),
            "e68fa7d9cdf7fc6ff1f78a856eed61a467f27282dd9b7153dffa79aae1440e2d",
        )

    @patch("rerun.local_request")
    def test_dry_run_is_offline(self, local):
        with patch("sys.argv", ["rerun.py"]), patch("builtins.print"):
            rerun.main()
        local.assert_not_called()

    @patch("rerun.local_request")
    def test_digest_mismatch_stops_before_generation(self, local):
        local.return_value = {"models": [{"name": self.protocol["model"], "digest": "different"}]}
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out.jsonl"
            with self.assertRaisesRegex(RuntimeError, "digest"):
                rerun.generate(self.protocol, self.requests, dest)
            self.assertFalse(dest.exists())
        local.assert_called_once_with("/api/tags")

    @patch("rerun.local_request")
    def test_failed_call_preserves_prior_rows_and_does_not_retry(self, local):
        model = {"name": self.protocol["model"], "digest": self.protocol["model_digest"]}
        tags = {"models": [model]}
        raw = {"done": True, "response": "{}", "prompt_eval_count": 13, "eval_count": 2}
        local.side_effect = [tags, raw, TimeoutError(), tags]
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            dest = Path(tmp) / "out.jsonl"
            with self.assertRaises(TimeoutError):
                rerun.generate(self.protocol, self.requests, dest)
            self.assertEqual(local.call_count, 3)
            with self.assertRaises(FileExistsError):
                rerun.generate(self.protocol, self.requests, dest)
            row = json.loads(dest.read_text(encoding="utf-8"))
            self.assertGreaterEqual(row.pop("wall_seconds"), 0)
            expected = dict(self.requests[0][0], response="{}", input_tokens=13, output_tokens=2)
            self.assertEqual(row, expected)

    @patch("rerun.local_request")
    def test_simulated_complete_run_can_be_scored_separately(self, local):
        from replay import load, replay

        data = load()
        model = {"name": self.protocol["model"], "digest": self.protocol["model_digest"]}
        local.side_effect = [{"models": [model]}] + [
            {"done": True, "response": row["response"], "prompt_eval_count": row["input_tokens"],
             "eval_count": row["output_tokens"]} for row in data[2]
        ]
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            path = Path(tmp) / "simulated.jsonl"
            rerun.generate(self.protocol, self.requests, path)
            self.assertEqual(replay(*load(path))["results"], replay(*data)["results"])
            self.assertEqual(local.call_count, 57)  # One model check and 56 simulated responses.
