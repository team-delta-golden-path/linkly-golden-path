import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "service-issue-form/scripts"))

import validate_request as vr

TEAMS = vr.load_teams()
FORM = (ROOT / ".github/ISSUE_TEMPLATE/new-service.yml").read_text()

CATALOGUE = {
    "queue": {
        "module": "service-identity",
        "default": "standard",
        "types": {"standard": {"fifo_queue": False}},
    },
    "postgres": {
        "module": "postgres",
        "default": "small",
        "tiers": {
            "small": {"instance_class": "db.t4g.micro"},
            "medium": {"instance_class": "db.t4g.medium"},
        },
    },
}


def body(**changes):
    fields = {
        "Service name": "link-preview",
        "Team": "Links",
        "Starting point": "New Go service",
        "AWS resources": "queue",
        "Source repository": "_No response_",
        "Source commit": "_No response_",
    }
    fields.update({k.replace("_", " "): v for k, v in changes.items()})
    return "\n\n".join(f"### {k}\n\n{v}" for k, v in fields.items())


def check(**changes):
    return vr.validate(body(**changes), TEAMS, CATALOGUE)


class ValidationTests(unittest.TestCase):

    def test_valid_request(self):
        request, errors = check()
        self.assertEqual(errors, [])
        self.assertEqual(request, {
            "service": "link-preview",
            "team": "links",
            "language": "go",
            "resources": {"queue": {"type": "standard"}},
            "source": None,
        })

    def test_service_names(self):
        for name in ["abc", "a1-b2", "a" * 30]:
            self.assertFalse(check(Service_name=name)[1], name)

        for name in ["", "ab", "a" * 31, "Link", "1abc", "-abc",
                     "abc-", "a--b", "a_b", "a b", "a;rm", "linkly-x",
                     "grafana", "argocd"]:
            self.assertTrue(check(Service_name=name)[1], name)

    def test_teams(self):
        for team in TEAMS:
            self.assertFalse(check(Team=team)[1], team)
        self.assertTrue(check(Team="marketing")[1])

    def test_supported_resources(self):
        for text, expected in [
            ("queue", {"queue": {"type": "standard"}}),
            ("QUEUE, Standard", {"queue": {"type": "standard"}}),
            ("postgres", {"postgres": {"size": "small"}}),
            ("postgres, medium", {"postgres": {"size": "medium"}}),
            ("", {}),
            ("_No response_", {}),
            ("None", {}),
        ]:
            with self.subTest(resource=text):
                request, errors = check(AWS_resources=text)
                self.assertEqual(errors, [])
                self.assertEqual(request["resources"], expected)

    def test_invalid_resources(self):
        for text in ["queue, fifo", "postgres, huge", "redshift", "vpc",
                     "queue\nqueue", "queue, standard, extra", "queue\n" * 21]:
            with self.subTest(resource=text):
                self.assertTrue(check(AWS_resources=text)[1])

    def test_source_validation(self):
        repo, sha = f"{vr.ORG}/code", "a" * 40
        self.assertFalse(check(
            Starting_point=vr.OWN_CODE, Source_repository=repo, Source_commit=sha
        )[1])

        for repository, commit in [
            (repo, ""), ("", sha), ("external/code", sha),
            (repo, "abc123"), (f"{vr.ORG}/..", sha),
        ]:
            self.assertTrue(check(
                Starting_point=vr.OWN_CODE,
                Source_repository=repository, Source_commit=commit
            )[1])

    def test_issue_body(self):
        self.assertTrue(vr.validate(None, TEAMS, CATALOGUE)[1])
        self.assertTrue(vr.validate(
            body() + "\n\n### Team\n\nLinks", TEAMS, CATALOGUE
        )[1])
        self.assertFalse(vr.validate(
            body().replace("\n", "\r\n"), TEAMS, CATALOGUE
        )[1])

    def test_unsafe_values_not_echoed(self):
        _, errors = check(AWS_resources="@everyone")
        self.assertNotIn("@everyone", "\n".join(errors))

    def test_empty_catalogue(self):
        self.assertFalse(vr.validate(body(AWS_resources=""), TEAMS, {})[1])
        self.assertTrue(vr.validate(body(), TEAMS, {})[1])

    def test_form_compatibility(self):
        self.assertEqual(tuple(re.findall(
            r"^      label: (.+)$", FORM, re.MULTILINE
        )), vr.HEADINGS)
        self.assertIn('labels: ["new-service"]', FORM)

        block = FORM.split("id: team\n", 1)[1].split("\n  - type:", 1)[0]
        self.assertEqual(re.findall(
            r"^        - (?:label: )?(.+)$", block, re.MULTILINE
        ), TEAMS)

    def test_catalogue_loading(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resources.json"

            with self.assertRaises(FileNotFoundError):
                vr.load_catalogue(path)

            path.write_text(json.dumps(CATALOGUE))
            self.assertEqual(vr.load_catalogue(path), CATALOGUE)

            path.write_text("invalid json")
            with self.assertRaises(json.JSONDecodeError):
                vr.load_catalogue(path)

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resources.json"
            path.write_text(json.dumps(CATALOGUE))

            for resource, expected in [("queue", 0), ("queue, fifo", 1)]:
                output = io.StringIO()
                with patch.dict(vr.os.environ, {"CATALOGUE_PATH": str(path)}), \
                     patch("sys.stdin", io.StringIO(body(AWS_resources=resource))), \
                     redirect_stdout(output):
                    self.assertEqual(vr.main(), expected)

                result = json.loads(output.getvalue())
                self.assertEqual(result["valid"], expected == 0)
                self.assertEqual(result["request"] is None, expected != 0)
                self.assertEqual(bool(result["errors"]), expected != 0)


if __name__ == "__main__":
    unittest.main()