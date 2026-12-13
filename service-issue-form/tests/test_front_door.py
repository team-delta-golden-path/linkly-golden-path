import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "service-issue-form" / "scripts"))

import front_door_runner as runner  # noqa: E402
import front_door_state as saved  # noqa: E402
from front_door_steps import STEPS, steps_for_run  # noqa: E402

TEMPLATE_BODY = "### Service name\n\nlink-preview\n\n### Source repository\n\n_No response_\n"
REPOSITORY_BODY = "### Service name\n\nlink-preview\n\n### Source repository\n\nteam-delta-golden-path/link-preview\n"


class FakeClient:
    def __init__(self, body=TEMPLATE_BODY, state="open", labels=("new-service",)):
        self.issue = {"state": state, "labels": [{"name": name} for name in labels], "body": body}
        self.comments = []
        self.labels_added = []
        self.closed = False

    def get_issue(self, number):
        return self.issue

    def find_status_comment(self, number):
        for comment in self.comments:
            if comment["body"].startswith(saved.MARKER):
                return comment
        return None

    def create_comment(self, number, body):
        comment = {"id": len(self.comments) + 1, "body": body}
        self.comments.append(comment)
        return comment

    def update_comment(self, comment_id, body):
        next(comment for comment in self.comments if comment["id"] == comment_id)["body"] = body

    def add_label(self, number, label):
        self.labels_added.append(label)

    def close_issue(self, number):
        self.closed = True

    def state(self):
        return saved.parse(self.find_status_comment(1)["body"])


def no_form_check(ctx):
    return None


def recorder(ran):
    return {step.number: (lambda ctx: ran.append(ctx.step.number)) for step in STEPS}


def go(client, run=1, handlers=None, env=None, sleep=lambda seconds: None, retry=False):
    handlers = {1: no_form_check, **(handlers or {})}
    return runner.run_steps(run, client, 1, handlers=handlers, env=env or {}, sleep=sleep, retry=retry)


def boom_at(number, error=None):
    def fail(ctx):
        raise error or runner.PermanentError("boom")

    return {number: fail}


class StepListTests(unittest.TestCase):
    def test_steps_are_numbered_one_to_thirty_seven_in_order(self):
        self.assertEqual([step.number for step in STEPS], list(range(1, 38)))

    def test_run_one_is_steps_1_to_27_and_run_two_is_28_to_37(self):
        self.assertEqual([step.number for step in steps_for_run(1)], list(range(1, 28)))
        self.assertEqual([step.number for step in steps_for_run(2)], list(range(28, 38)))

    def test_adr_always_run_steps(self):
        self.assertEqual([step.number for step in STEPS if step.always_run], [1, 2, 28, 30])


class FreshRunTests(unittest.TestCase):
    def test_a_fresh_run_makes_one_comment_and_finishes_every_step(self):
        client = FakeClient()
        self.assertEqual(go(client), 0)
        self.assertEqual(len(client.comments), 1)
        state = client.state()
        done = [number for number, status in state.steps.items() if status in saved.FINISHED]
        self.assertEqual(done, list(range(1, 28)))
        self.assertTrue(all(state.steps[number] == saved.PENDING for number in range(28, 38)))

    def test_step_26_adds_the_deployed_label(self):
        client = FakeClient()
        go(client)
        self.assertEqual(client.labels_added, ["deployed-to-dev"])

    def test_a_closed_issue_or_one_without_the_label_is_left_alone(self):
        for client in (FakeClient(state="closed"), FakeClient(labels=())):
            self.assertEqual(go(client), 0)
            self.assertEqual(client.comments, [])


class ResumeTests(unittest.TestCase):
    def test_failure_at_step_5_saves_steps_1_to_4_as_done(self):
        client = FakeClient()
        self.assertEqual(go(client, handlers=boom_at(5)), 1)
        state = client.state()
        self.assertEqual([state.steps[n] for n in range(1, 5)], ["done"] * 4)
        self.assertEqual(state.steps[5], "failed")
        self.assertEqual(state.steps[6], "pending")
        self.assertEqual(state.note, "boom")

    def test_a_rerun_after_step_5_failed_does_not_repeat_steps_3_and_4(self):
        client = FakeClient()
        go(client, handlers=boom_at(5))
        ran = []
        self.assertEqual(go(client, handlers=recorder(ran)), 0)
        self.assertNotIn(3, ran)
        self.assertNotIn(4, ran)
        self.assertEqual(ran[:3], [1, 2, 5])
        self.assertEqual(len(client.comments), 1)

    def test_always_run_steps_run_again_even_though_they_are_done(self):
        client = FakeClient()
        go(client)
        ran = []
        go(client, handlers=recorder(ran))
        self.assertEqual(ran, [1, 2])

    def test_a_rerun_clears_the_failure_note_once_the_step_passes(self):
        client = FakeClient()
        go(client, handlers=boom_at(5))
        go(client)
        self.assertEqual(client.state().note, "")


class SkipTests(unittest.TestCase):
    def test_repository_steps_are_skipped_on_the_template_path(self):
        client = FakeClient(body=TEMPLATE_BODY)
        ran = []
        go(client, handlers=recorder(ran))
        self.assertNotIn(10, ran)
        self.assertNotIn(11, ran)
        self.assertEqual(client.state().steps[10], "skipped")

    def test_repository_steps_run_when_a_source_repository_is_given(self):
        client = FakeClient(body=REPOSITORY_BODY)
        ran = []
        go(client, handlers=recorder(ran))
        self.assertIn(10, ran)
        self.assertIn(11, ran)


class RetryTests(unittest.TestCase):
    def test_a_temporary_failure_is_retried_after_10_30_and_90_seconds_then_fails(self):
        client, waits, calls = FakeClient(), [], []

        def flaky(ctx):
            calls.append(1)
            raise runner.TemporaryError("rate limit")

        self.assertEqual(go(client, handlers={3: flaky}, sleep=waits.append), 1)
        self.assertEqual(len(calls), 4)
        self.assertEqual(waits, [10, 30, 90])
        self.assertEqual(client.state().steps[3], "failed")
        self.assertIn("Failed after retries", client.state().note)

    def test_a_temporary_failure_that_clears_carries_on(self):
        client, calls = FakeClient(), []

        def flaky(ctx):
            calls.append(1)
            if len(calls) == 1:
                raise runner.TemporaryError("timeout")

        self.assertEqual(go(client, handlers={3: flaky}), 0)
        self.assertEqual(len(calls), 2)

    def test_a_permanent_failure_is_never_retried(self):
        client, calls = FakeClient(), []

        def not_in_team(ctx):
            calls.append(1)
            raise runner.PermanentError("Requester is not in the team.")

        self.assertEqual(go(client, handlers={2: not_in_team}), 1)
        self.assertEqual(len(calls), 1)


class RunTwoTests(unittest.TestCase):
    def finished_run_one(self):
        client = FakeClient()
        go(client)
        return client

    def test_run_two_stops_unless_dev_tested_is_selected(self):
        client = self.finished_run_one()
        self.assertEqual(go(client, run=2, env={"DEV_TESTED": "false"}), 1)
        self.assertEqual(client.state().steps[28], "failed")
        self.assertFalse(client.closed)

    def test_run_two_stops_when_run_one_is_not_finished(self):
        client = FakeClient()
        go(client, handlers=boom_at(5))
        self.assertEqual(go(client, run=2, env={"DEV_TESTED": "true"}), 1)
        self.assertEqual(client.state().steps[29], "failed")
        self.assertIn("5", client.state().note)

    def test_run_two_finishes_labels_and_closes_the_issue(self):
        client = self.finished_run_one()
        self.assertEqual(go(client, run=2, env={"DEV_TESTED": "true"}), 0)
        self.assertTrue(client.closed)
        self.assertIn("completed", client.labels_added)
        self.assertEqual([client.state().steps[n] for n in range(28, 38)], ["done"] * 10)


class RetryGuardTests(unittest.TestCase):
    def test_a_retry_after_a_failure_resumes_from_the_failed_step(self):
        client = FakeClient()
        go(client, handlers=boom_at(5))
        ran = []
        self.assertEqual(go(client, handlers=recorder(ran), retry=True), 0)
        self.assertIn(5, ran)
        self.assertNotIn(3, ran)

    def test_a_retry_when_everything_is_finished_does_nothing(self):
        client = FakeClient()
        go(client)
        ran = []
        self.assertEqual(go(client, handlers=recorder(ran), retry=True), 0)
        self.assertEqual(ran, [])

    def test_a_double_retry_only_resumes_once(self):
        client = FakeClient()
        go(client, handlers=boom_at(5))
        first, second = [], []
        go(client, handlers=recorder(first), retry=True)
        go(client, handlers=recorder(second), retry=True)
        self.assertIn(5, first)
        self.assertEqual(second, [])
        self.assertEqual(len(client.comments), 1)

    def test_a_retry_when_the_second_attempt_fails_again_can_be_retried_again(self):
        client = FakeClient()
        go(client, handlers=boom_at(5))
        go(client, handlers=boom_at(5), retry=True)
        ran = []
        go(client, handlers=recorder(ran), retry=True)
        self.assertIn(5, ran)

    def test_a_retry_with_no_status_comment_starts_fresh(self):
        client = FakeClient()
        ran = []
        go(client, handlers=recorder(ran), retry=True)
        self.assertEqual(ran[0], 1)
        self.assertIn(27, ran)

    def test_a_normal_run_is_not_stopped_by_the_guard(self):
        client = FakeClient()
        go(client)
        ran = []
        go(client, handlers=recorder(ran))
        self.assertEqual(ran, [1, 2])


class ReportFailureTests(unittest.TestCase):
    def test_a_step_left_running_when_the_run_died_is_marked_failed(self):
        client = FakeClient()
        go(client)
        state = client.state()
        state.steps[6] = saved.RUNNING
        saved.StateStore(client, 1).load()
        client.comments[0]["body"] = saved.render(state)
        self.assertEqual(runner.report_failure(client, 1), 0)
        self.assertEqual(client.state().steps[6], "failed")
        self.assertIn("ended unexpectedly", client.state().note)

    def test_nothing_happens_when_there_is_no_status_comment(self):
        client = FakeClient()
        self.assertEqual(runner.report_failure(client, 1), 0)
        self.assertEqual(client.comments, [])


class StateCommentTests(unittest.TestCase):
    def test_state_survives_being_written_and_read(self):
        state = saved.RequestState({3: saved.FAILED, 1: saved.DONE}, "Something went wrong")
        again = saved.parse(saved.render(state))
        self.assertEqual(again.steps, state.steps)
        self.assertEqual(again.note, "Something went wrong")

    def test_text_in_a_note_cannot_close_the_hidden_comment(self):
        state = saved.RequestState({}, "bad --> <script>")
        body = saved.render(state)
        self.assertEqual(body.splitlines()[1].count("-->"), 1)
        self.assertEqual(saved.parse(body).note, "bad --> <script>")

    def test_an_unreadable_comment_gives_a_fresh_state(self):
        state = saved.parse(f"{saved.MARKER}\n<!-- state: not json -->")
        self.assertTrue(all(status == saved.PENDING for status in state.steps.values()))

    def test_a_note_never_pings_anyone(self):
        self.assertNotIn("@", runner._safe("ask @someone about it"))

    def test_the_comment_tells_people_how_to_resume(self):
        state = saved.RequestState({3: saved.FAILED}, "boom")
        self.assertIn("/retry", saved.render(state))
        self.assertIn("Stopped at step 3", saved.render(state))


if __name__ == "__main__":
    unittest.main()
