import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "service-issue-form" / "scripts"))

import validate_request as vr  # noqa: E402

FORM = (ROOT / ".github" / "ISSUE_TEMPLATE" / "new-service.yml").read_text()
TEAMS = vr.load_teams()

# A pretend platform repository: one folder with a Terraform file per module.
MODULES_ROOT = Path(tempfile.mkdtemp())
for module in [*vr.RESOURCES, "vpc"]:
    (MODULES_ROOT / module).mkdir()
    (MODULES_ROOT / module / "main.tf").write_text("")
MODULES = vr.available_modules(MODULES_ROOT)


def body(**changes):
    values = {
        "Service name": "link-preview",
        "Team": "Links",
        "AWS resources": "postgres, medium\nqueue",
        "Source repository": "_No response_",
        "Source commit": "_No response_",
    }
    values.update({key.replace("_", " "): value for key, value in changes.items()})
    return "\n\n".join(f"### {heading}\n\n{value}" for heading, value in values.items())


def check(**changes):
    return vr.validate(body(**changes), TEAMS, MODULES)


def errors_for(**changes):
    return check(**changes)[1]


class ValidateTests(unittest.TestCase):
    def test_good_request(self):
        request, errors = check()
        self.assertEqual(errors, [])
        self.assertEqual(
            request,
            {
                "service": "link-preview",
                "team": "links",
                "resources": {
                    "postgres": {"option": "Medium", "instance_class": "db.t4g.medium"},
                    "queue": {"option": "Standard", "fifo": False},
                },
                "source": None,
            },
        )

    def test_windows_line_endings(self):
        self.assertEqual(vr.validate(body().replace("\n", "\r\n"), TEAMS, MODULES)[1], [])

    def test_good_names(self):
        for name in ["abc", "a1-b2", "a" * 30]:
            self.assertEqual(errors_for(Service_name=name), [], name)

    def test_bad_names(self):
        for name in ["", "ab", "a" * 31, "Link", "1abc", "-abc", "abc-", "a--b", "a_b", "a b", "a;rm", "linkly-x"]:
            self.assertTrue(errors_for(Service_name=name), name)

    def test_every_squad_is_accepted(self):
        self.assertEqual(TEAMS, ["Links", "Analytics", "Accounts", "Growth", "Integrations", "Mobile"])
        for team in TEAMS:
            self.assertEqual(errors_for(Team=team), [], team)

    def test_unknown_team(self):
        self.assertTrue(errors_for(Team="marketing"))

    def test_resources_are_optional(self):
        for value in ["", "_No response_", "None", "   \n  "]:
            request, errors = check(AWS_resources=value)
            self.assertEqual((request["resources"], errors), ({}, []), value)

    def test_queue_passes(self):
        request, errors = check(AWS_resources="queue")
        self.assertEqual((request["resources"], errors), ({"queue": {"option": "Standard", "fifo": False}}, []))

    def test_redshift_fails_with_a_clear_message(self):
        errors = errors_for(AWS_resources="redshift")
        self.assertEqual(len(errors), 1)
        self.assertIn("`redshift` is not available", errors[0])
        self.assertIn("no Terraform module", errors[0])
        self.assertIn("queue", errors[0])  # lists what is available

    def test_one_bad_line_does_not_hide_the_good_ones(self):
        request, errors = check(AWS_resources="queue\nredshift\nbucket")
        self.assertEqual(sorted(request["resources"]), ["bucket", "queue"])
        self.assertEqual(len(errors), 1)

    def test_resource_without_a_module_is_rejected(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertTrue(vr.validate(body(AWS_resources="queue"), TEAMS, vr.available_modules(empty))[1])

    def test_module_the_form_cannot_size_yet(self):
        errors = errors_for(AWS_resources="vpc")
        self.assertEqual(len(errors), 1)
        self.assertIn("cannot size it yet", errors[0])

    def test_typing_is_forgiving(self):
        for text in ["Queue", "  queue  ", "QUEUE,   standard", "queue , Standard"]:
            self.assertEqual(check(AWS_resources=text)[1], [], text)

    def test_default_size_is_the_first_option(self):
        self.assertEqual(check(AWS_resources="postgres")[0]["resources"]["postgres"]["option"], "Small")

    def test_every_option_is_accepted(self):
        for key, options in vr.RESOURCES.items():
            for choice, settings in options.items():
                request, errors = check(AWS_resources=f"{key}, {choice}")
                self.assertEqual(errors, [], f"{key} {choice}")
                self.assertEqual(request["resources"][key], {"option": "FIFO" if choice == "fifo" else choice.capitalize(), **settings})

    def test_made_up_size_is_rejected(self):
        for key in vr.RESOURCES:
            self.assertTrue(errors_for(AWS_resources=f"{key}, huge"), key)

    def test_same_resource_twice(self):
        self.assertTrue(errors_for(AWS_resources="queue\nqueue, fifo"))

    def test_too_many_lines(self):
        self.assertTrue(errors_for(AWS_resources="queue\n" * 21))

    def test_extra_words_are_rejected(self):
        self.assertTrue(errors_for(AWS_resources="postgres, medium, extra"))

    def test_no_modules_folder_means_no_modules_yet(self):
        self.assertEqual(vr.available_modules(MODULES_ROOT / "nope"), [])
        with mock.patch.dict(vr.os.environ, {}, clear=True):
            self.assertEqual(vr.available_modules(), [])

    def test_no_modules_folder_and_no_resources_is_valid(self):
        for text in ["", "_No response_"]:
            request, errors = vr.validate(body(AWS_resources=text), TEAMS, vr.available_modules(MODULES_ROOT / "nope"))
            self.assertEqual((request["resources"], errors), ({}, []), text)

    def test_no_modules_folder_and_a_resource_says_none_yet(self):
        errors = vr.validate(body(AWS_resources="queue"), TEAMS, vr.available_modules(MODULES_ROOT / "nope"))[1]
        self.assertEqual(len(errors), 1)
        self.assertIn("none yet", errors[0])

    def test_request_with_no_resources_is_labelled_when_folder_is_missing(self):
        code, calls = MainTests().run_main(body(AWS_resources=""), modules_dir=MODULES_ROOT / "nope")
        self.assertEqual((code, MainTests().added(calls)), (0, ["request-valid"]))

    def test_source_needs_both(self):
        self.assertTrue(errors_for(Source_repository=f"{vr.ORG}/code"))
        self.assertTrue(errors_for(Source_commit="a" * 40))
        self.assertEqual(errors_for(Source_repository=f"{vr.ORG}/code", Source_commit="a" * 40), [])

    def test_source_format(self):
        self.assertTrue(errors_for(Source_repository="someone-else/code", Source_commit="a" * 40))
        self.assertTrue(errors_for(Source_repository=f"{vr.ORG}/..", Source_commit="a" * 40))
        self.assertTrue(errors_for(Source_repository=f"{vr.ORG}/code", Source_commit="abc123"))

    def test_duplicate_heading(self):
        self.assertTrue(vr.validate(body() + "\n\n### Team\n\nLinks", TEAMS, MODULES)[1])

    def test_empty_body(self):
        self.assertTrue(vr.validate(None, TEAMS, MODULES)[1])

    def test_rejected_values_are_not_echoed(self):
        request, errors = check(Service_name="@everyone", Team="@someone", AWS_resources="@everyone")
        self.assertNotIn("@", vr.build_comment(request, errors))


class FormTests(unittest.TestCase):
    def options(self, field_id):
        block = FORM.split(f"id: {field_id}\n", 1)[1].split("\n  - type:", 1)[0]
        return re.findall(r"^        - (?:label: )?(.+)$", block, re.MULTILINE)

    def test_form_matches_validator(self):
        self.assertEqual(self.options("team"), vr.load_teams())
        self.assertEqual(tuple(re.findall(r"^      label: (.+)$", FORM, re.MULTILINE)), vr.HEADINGS)

    def test_resources_are_typed_not_picked(self):
        block = FORM.split("id: resources\n", 1)[1].split("\n  - type:", 1)[0]
        self.assertIn("type: textarea", FORM)
        self.assertNotIn("dropdown\n    id: postgres", FORM)
        self.assertIn("required: false", block)

    def test_form_adds_label(self):
        self.assertIn(f'labels: ["{vr.REQUEST_LABEL}"]', FORM)


class MainTests(unittest.TestCase):
    def run_main(self, issue_body, state="open", modules_dir=MODULES_ROOT):
        calls = []

        def fake(method, path, payload=None, allow_missing=False):
            calls.append((method, path, payload))
            if method == "GET" and path == "/issues/7":
                return {"state": state, "body": issue_body, "labels": [{"name": "new-service"}]}
            return [] if method == "GET" else None

        with mock.patch.object(vr, "github", fake), mock.patch.dict(
            vr.os.environ, {"ISSUE_NUMBER": "7", "MODULES_DIR": str(modules_dir)}, clear=True
        ), redirect_stdout(io.StringIO()):
            return vr.main(), calls

    def added(self, calls):
        return [p["labels"][0] for m, path, p in calls if m == "POST" and path.endswith("/labels")]

    def test_valid_request_is_labelled(self):
        code, calls = self.run_main(body())
        self.assertEqual((code, self.added(calls)), (0, ["request-valid"]))

    def test_invalid_request_loses_pass(self):
        code, calls = self.run_main(body(Service_name="Bad Name"))
        self.assertEqual((code, self.added(calls)), (1, ["request-invalid"]))
        self.assertIn(("DELETE", "/issues/7/labels/request-valid", None), calls)

    def test_closed_issue_is_ignored(self):
        code, calls = self.run_main(body(), state="closed")
        self.assertEqual((code, len(calls)), (0, 1))


if __name__ == "__main__":
    unittest.main()
