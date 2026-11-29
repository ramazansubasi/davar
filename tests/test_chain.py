"""Tests the counting of the full process: which step comes next, when it stops, what it reports."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import chain  # noqa: E402

NAMES = {key: key.upper() for key in chain.STEPS}


def walk(run, outcomes):
    """Run through the steps, ending each as `outcomes` says (done by default); returns the keys started."""
    started = []
    key = run.next()
    while key is not None:
        started.append(key)
        run.ended(key, outcomes.get(key, "done"))
        key = run.next()
    return started


class FullProcess(unittest.TestCase):
    def test_the_steps_run_in_their_own_order(self):
        run = chain.Run(["social_clips", "transcribe", "rough_cut"])
        self.assertEqual(walk(run, {}), ["transcribe", "rough_cut", "social_clips"])

    def test_a_later_step_that_fails_does_not_stop_the_rest(self):
        run = chain.Run(["transcribe", "rough_cut", "content", "titles"])
        self.assertEqual(walk(run, {"rough_cut": "failed", "content": "skipped"}),
                         ["transcribe", "rough_cut", "content", "titles"])

    def test_a_step_the_others_need_stops_them(self):
        run = chain.Run(["audio", "transcribe", "rough_cut"])
        self.assertEqual(walk(run, {"transcribe": "failed"}), ["audio", "transcribe"])
        self.assertEqual(run.left(), ["rough_cut"])
        self.assertIn("TRANSCRIBE", run.report(NAMES).splitlines()[-1])

    def test_a_skipped_transcript_does_not_stop_them(self):
        run = chain.Run(["transcribe", "rough_cut"])
        self.assertEqual(walk(run, {"transcribe": "skipped"}), ["transcribe", "rough_cut"])

    def test_stopping_waits_for_the_step_under_way(self):
        run = chain.Run(["transcribe", "rough_cut", "content"])
        self.assertEqual(run.next(), "transcribe")
        run.stop()
        run.ended("transcribe", "done")
        self.assertIsNone(run.next())
        self.assertEqual(run.left(), ["rough_cut", "content"])

    def test_the_report_says_how_each_step_went(self):
        times = iter([0.0, 600.0])
        run = chain.Run(["transcribe", "rough_cut", "content"], clock=lambda: next(times))
        run.next()
        run.ended("transcribe", "done")
        run.next()
        run.ended("rough_cut", "skipped", "no transcript")
        run.stop()
        lines = run.report(NAMES).splitlines()
        self.assertIn("10", lines[0], "ten minutes")
        self.assertEqual(len(lines), 5)
        self.assertTrue(lines[1].startswith("  1. TRANSCRIBE: "))
        self.assertTrue(lines[2].endswith("(no transcript)"))
        self.assertTrue(lines[3].startswith("  3. CONTENT: "))

    def test_a_short_process_is_told_in_seconds(self):
        times = iter([0.0, 45.0])
        run = chain.Run(["publish"], clock=lambda: next(times))
        run.ended(run.next(), "done")
        self.assertIn("45 s", run.report(NAMES).splitlines()[0])


if __name__ == "__main__":
    unittest.main()
