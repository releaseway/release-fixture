"""A campaign is rerun in full only when every failure is a hosted runner that never came online."""
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
decide = runpy.run_path(str(ROOT / "scripts/rerun-unacquired-campaign.py"))["decide"]
LOST = [{"message": "The job was not acquired by Runner of type hosted even after multiple attempts"}]
RUN = {"status": "completed", "conclusion": "failure", "run_attempt": 1}


def job(number, name, conclusion="success", **extra):
    return {"id": number, "name": name, "conclusion": conclusion, **extra}


def lost(number, name):
    return job(number, name, "cancelled", runner_name=None, runner_id=0, steps=[])


def annotations(job):
    return LOST if job["id"] in {1, 5, 9} else [{"message": "Process completed with exit code 1."}]


class RerunTests(unittest.TestCase):
    def check(self, jobs, children=(), attempt=1, run=RUN):
        return decide(dict(run, run_attempt=attempt), attempt, jobs, annotations, children)

    def test_lost_runner_and_its_check_gate_trigger_a_full_rerun(self):
        rerun, reason = self.check([lost(1, "prebuilt-macos / validate (macos-arm64, macos-26)"),
                                    job(2, "prebuilt-macos / homebrew-check", "failure"),
                                    job(3, "prebuilt-macos / publish", "skipped")])
        self.assertTrue(rerun, reason)

    def test_negative_cases_failure_is_explained_only_by_a_child_that_lost_a_runner(self):
        parent = [job(4, "negative-cases", "failure")]
        child_lost = [lost(5, "reject / validate (macos-arm64, macos-26)"), job(6, "reject / homebrew-check", "failure")]
        child_expected = [job(7, "reject / publish", "failure")]
        self.assertTrue(self.check(parent, [child_expected, child_lost])[0])
        self.assertFalse(self.check(parent, [child_expected])[0])
        self.assertFalse(self.check(parent)[0])

    def test_real_failures_never_rerun_even_beside_a_lost_runner(self):
        for other in [job(8, "consumers (linux-x86_64, ubuntu-24.04)", "failure"),
                      job(8, "other / homebrew-check", "failure"),
                      job(8, "source-r0 / publish", "failure")]:
            with self.subTest(other=other["name"]):
                self.assertFalse(self.check([lost(1, "prebuilt-macos / validate (macos-arm64, macos-26)"), other])[0])

    def test_manual_cancellation_is_not_a_lost_runner(self):
        manual = job(2, "source-r0 / validate (macos-arm64, macos-26)", "cancelled", runner_name=None, runner_id=0, steps=[])
        self.assertFalse(self.check([manual])[0])
        started = lost(1, "x / validate (a, b)"); started["steps"] = [{"name": "Set up job"}]
        self.assertFalse(self.check([started])[0])

    def test_attempt_limit_and_run_state(self):
        jobs = [lost(1, "prebuilt-macos / validate (macos-arm64, macos-26)")]
        self.assertTrue(self.check(jobs, attempt=3)[0])
        self.assertFalse(self.check(jobs, attempt=4)[0])
        self.assertFalse(self.check(jobs, run=dict(RUN, conclusion="success"))[0])
        self.assertFalse(decide(dict(RUN, run_attempt=2), 1, jobs, annotations)[0])


if __name__ == "__main__":
    unittest.main()
