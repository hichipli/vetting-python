"""Offline regression tests for JSONL batch checkpoints."""

import asyncio
import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import AsyncMock, patch

from vetting_python.batch import finished_ids, run_batch
from vetting_python.cli import main
from vetting_python.core.models import VettingResponse


class BatchResumeTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "in.jsonl"
        self.out = Path(tmp.name) / "out.jsonl"
        self.source.write_text('{"id":1,"message":"a"}\n{"id":2,"message":"b"}\n', encoding="utf-8")
        self.reply = VettingResponse(content="你好", mode="vetting", verification_passed=True)
        self.profile = AsyncMock()
        self.profile.ask_async.return_value = self.reply

    def batch(self):
        return asyncio.run(run_batch({"t": self.profile}, str(self.source), str(self.out),
                                     concurrency=1, log=StringIO()))

    def check_resume(self, prefix):
        self.out.write_bytes(prefix)
        result = self.batch()
        self.assertEqual((result["skipped"], result["passed"]), (1, 1))
        data = self.out.read_bytes()
        self.assertTrue(data.startswith(prefix + b"\n"))
        self.assertEqual(json.loads(data[len(prefix) + 1:])["id"], 2)
        self.assertEqual(finished_ids(self.out), {"1", "2"})
        self.assertEqual(self.batch()["skipped"], 2)
        self.assertEqual(self.out.read_bytes(), data)
        self.profile.ask_async.assert_awaited_once_with("b", history=None)

    def test_truncated_record(self):
        self.check_resume(b'{"id":1}\n{"id":2,"content":')

    def test_partial_utf8_character(self):
        self.check_resume(b'{"id":1}\n{"id":2,"content":"\xe4\xbd')

    def test_complete_record_without_newline(self):
        self.check_resume(b'{"id":1,"content":"ok"}')

    def test_retry_until_success(self):
        self.profile.ask_async.side_effect = [self.reply, ValueError("offline"), self.reply]
        self.assertEqual(self.batch()["errors"], 1)
        self.assertEqual(finished_ids(self.out), {"1"})
        self.assertEqual(self.batch()["passed"], 1)
        self.assertEqual(self.batch()["skipped"], 2)
        rows = [json.loads(line) for line in self.out.read_bytes().splitlines()]
        self.assertEqual([(r["id"], "error" in r) for r in rows], [(1, False), (2, True), (2, False)])

    def test_no_pending_jobs_preserves_missing_newline(self):
        data = b'{"id":1}\n{"id":2}'
        self.out.write_bytes(data)
        self.assertEqual(self.batch()["skipped"], 2)
        self.assertEqual(self.out.read_bytes(), data)
        self.profile.ask_async.assert_not_awaited()

    def test_cli_resume_and_explicit_overwrite(self):
        self.out.write_bytes(b'{"id":1,"profile":"t"}')
        args = ["batch", str(self.source), "-o", str(self.out), "--profile", "t", "--concurrency", "2"]
        with patch("vetting_python.cli._load_profiles", return_value=({"t": self.profile}, {}, {})):
            self.assertEqual(main(args), 0)
            self.profile.ask_async.assert_awaited_once_with("b", history=None)
            self.assertEqual(main(args + ["--no-resume"]), 0)
        self.assertEqual(self.profile.ask_async.await_count, 3)
        rows = [json.loads(line) for line in self.out.read_bytes().splitlines()]
        self.assertCountEqual([r["id"] for r in rows], [1, 2])
        self.assertTrue(all(r["passed"] for r in rows))

    def test_changed_request_or_profile_stops_before_work(self):
        self.batch()
        saved = self.out.read_bytes()
        self.profile.ask_async.reset_mock()
        for change in ({"message": "new"}, {"profile": "other"},
                       {"history": [{"role": "user", "content": "old"}]}):
            with self.subTest(change=change):
                jobs = [{"id": 3, "message": "new"}, {"id": 2, "message": "b", **change}]
                self.source.write_text("\n".join(map(json.dumps, jobs)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "new output file"):
                    self.batch()
                self.assertEqual(self.out.read_bytes(), saved)
                self.profile.ask_async.assert_not_awaited()

    def test_changed_model_policy_or_endpoint(self):
        from vetting_python import Vetting

        def run(model="m", policy="private rule", url="http://localhost:8000/v1"):
            with patch.dict("os.environ", {"OLLAMA_BASE_URL": url}):
                self.profile = Vetting("ollama/" + model, policy=policy)
            self.profile.ask_async = AsyncMock(return_value=self.reply)
            return self.batch()

        self.assertEqual(run()["passed"], 2)
        self.assertNotIn(b"private rule", self.out.read_bytes())
        self.assertEqual(run()["skipped"], 2)
        for change in ({"model": "m2"}, {"policy": "different"}, {"url": "http://localhost:9000/v1"}):
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, "new output file"):
                    run(**change)
                self.profile.ask_async.assert_not_awaited()

    def test_legacy_warns_and_checks_known_profile(self):
        self.out.write_bytes(b'{"id":1,"profile":"t"}\n')
        log = StringIO()
        asyncio.run(run_batch({"t": self.profile}, str(self.source), str(self.out), log=log))
        self.assertIn("older results", log.getvalue())
        self.out.write_bytes(b'{"id":1,"profile":"other"}\n')
        with self.assertRaisesRegex(ValueError, "new output file"):
            self.batch()

    def test_overwrite_cannot_destroy_input(self):
        original = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, "different files"):
            asyncio.run(run_batch({"t": self.profile}, str(self.source), str(self.source), resume=False))
        self.assertEqual(self.source.read_bytes(), original)
