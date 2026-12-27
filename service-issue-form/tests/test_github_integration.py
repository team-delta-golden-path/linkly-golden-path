"""Test GitHub integration, team authorisation and source verification."""

import json
import subprocess
import unittest
from unittest.mock import patch

from test_validate_request import vr, body, CATALOGUE, TEAMS


COMMIT = "a" * 40
REPOSITORY = "team-delta-golden-path/existing-app"


def issue(state="OPEN", content=None, labels=None):
    return {
        "body": body() if content is None else content,
        "state": state,
        "labels": [
            {"name": label}
            for label in (
                ["new-service"] if labels is None else labels
            )
        ],
        "author": {"login": "developer"},
    }


def service_request(source=None):
    return {
        "service": "link-preview",
        "team": "links",
        "resources": {"queue": {"type": "standard"}},
        "requester": "developer",
        "body_hash": vr.body_hash(body()),
        "source": source,
    }


class GitHubIntegrationTests(unittest.TestCase):

    def setUp(self):
        mocks = {
            "load_catalogue": CATALOGUE,
            "load_teams": TEAMS,
            "github": "",
            "report_validation": None,
            "write_outputs": None,
            "authorise_team": True,
        }

        for name, value in mocks.items():
            patcher = patch.object(vr, name, return_value=value)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

        env = patch.dict(vr.os.environ, {
            "CATALOGUE_PATH": "resources.json",
            "GITHUB_REPOSITORY": (
                "team-delta-golden-path/linkly-golden-path"
            ),
            "PLATFORM_TOKEN": "test-platform-token",
        })

        env.start()
        self.addCleanup(env.stop)

    def test_valid_request(self):
        with patch.object(vr, "get_issue", return_value=issue()):
            self.assertEqual(vr.validate_issue("42"), 0)

        self.authorise_team.assert_called_once_with(
            "developer", "links"
        )
        self.github.assert_not_called()
        self.report_validation.assert_not_called()

        valid, request = self.write_outputs.call_args.args
        self.assertTrue(valid)
        self.assertEqual(request["service"], "link-preview")
        self.assertEqual(request["requester"], "developer")
        self.assertEqual(request["body_hash"], vr.body_hash(body()))

    def test_valid_source_request(self):
        source_issue = issue(content=body(
            Starting_point=vr.OWN_CODE,
            Source_repository=REPOSITORY,
            Source_commit=COMMIT,
        ))

        with patch.object(vr, "get_issue", return_value=source_issue):
            self.assertEqual(vr.validate_issue("42"), 0)

        valid, request = self.write_outputs.call_args.args

        self.assertTrue(valid)
        self.assertEqual(
            request["source"]["repository_name"],
            "existing-app",
        )
        self.assertEqual(request["source"]["commit"], COMMIT)
        self.github.assert_not_called()

    def test_invalid_request(self):
        invalid = issue(
            content=body(AWS_resources="queue,fifo"),
            labels=["new-service", "request-valid"],
        )

        with patch.object(vr, "get_issue", return_value=invalid):
            self.assertEqual(vr.validate_issue("42"), 0)

        self.authorise_team.assert_not_called()
        self.github.assert_called_once_with(
            "issue", "edit", "42", "--remove-label", "request-valid"
        )
        self.assertTrue(self.report_validation.call_args.args[1])
        self.write_outputs.assert_called_once_with(False, None)

    def test_unauthorised_request(self):
        self.authorise_team.return_value = False

        with patch.object(vr, "get_issue", return_value=issue()):
            self.assertEqual(vr.validate_issue("42"), 0)

        self.github.assert_not_called()
        self.report_validation.assert_called_once_with(
            "42",
            ["You must be an active member of the selected team."],
        )
        self.write_outputs.assert_called_once_with(False, None)

    def test_closed_issue(self):
        with patch.object(
            vr, "get_issue", return_value=issue(state="CLOSED")
        ):
            self.assertEqual(vr.validate_issue("42"), 0)

        self.github.assert_not_called()
        self.authorise_team.assert_not_called()
        self.report_validation.assert_not_called()
        self.write_outputs.assert_called_once_with(False, None)

    def test_edited_request(self):
        updated = issue(
            content=body(Service_name="another-service")
        )

        with patch.object(
            vr, "get_issue", side_effect=[issue(), updated]
        ):
            self.assertEqual(vr.validate_issue("42"), 0)

        self.github.assert_not_called()
        self.report_validation.assert_not_called()
        self.write_outputs.assert_called_once_with(False, None)

    def test_github_failure(self):
        self.github.side_effect = subprocess.CalledProcessError(
            1, ["gh", "issue", "view"]
        )

        with self.assertRaises(subprocess.CalledProcessError):
            vr.validate_issue("42")

        self.report_validation.assert_not_called()
        self.write_outputs.assert_not_called()

    def test_authorisation_failure(self):
        self.authorise_team.side_effect = subprocess.CalledProcessError(
            1, ["gh", "api"]
        )

        with patch.object(vr, "get_issue", return_value=issue()):
            with self.assertRaises(subprocess.CalledProcessError):
                vr.validate_issue("42")

        self.github.assert_not_called()
        self.report_validation.assert_not_called()
        self.write_outputs.assert_not_called()


class AuthorisationTests(unittest.TestCase):

    def setUp(self):
        env = patch.dict(vr.os.environ, {
            "PLATFORM_TOKEN": "test-platform-token",
        })

        env.start()
        self.addCleanup(env.stop)

    def test_active_member(self):
        with patch.object(
            vr, "github", return_value="developer\nanother-user\n"
        ):
            self.assertTrue(
                vr.authorise_team("developer", "links")
            )

    def test_non_member(self):
        with patch.object(
            vr, "github", return_value="another-user\n"
        ):
            self.assertFalse(
                vr.authorise_team("developer", "links")
            )

    def test_empty_team(self):
        with patch.object(vr, "github", return_value=""):
            self.assertFalse(
                vr.authorise_team("developer", "links")
            )

    def test_case_insensitive_username(self):
        with patch.object(
            vr, "github", return_value="Developer\n"
        ):
            self.assertTrue(
                vr.authorise_team("developer", "links")
            )

    def test_correct_token_and_endpoint(self):
        with patch.object(
            vr, "github", return_value="developer\n"
        ) as github:
            vr.authorise_team("developer", "links")

        github.assert_called_once_with(
            "api",
            "--paginate",
            "orgs/team-delta-golden-path/teams/links/members",
            "--jq", ".[].login",
            token="test-platform-token",
        )

    def test_api_failure(self):
        with patch.object(
            vr,
            "github",
            side_effect=subprocess.CalledProcessError(
                1, ["gh", "api"]
            ),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                vr.authorise_team("developer", "links")


class SourceVerificationTests(unittest.TestCase):

    def setUp(self):
        self.request = service_request({
            "repository": REPOSITORY,
            "repository_name": "existing-app",
            "commit": COMMIT,
        })

        env = patch.dict(vr.os.environ, {
            "SOURCE_TOKEN": "test-source-token",
        })

        env.start()
        self.addCleanup(env.stop)

    def test_template_request(self):
        with patch.object(vr, "github") as github:
            self.assertEqual(
                vr.verify_source(service_request()), []
            )

        github.assert_not_called()

    def test_valid_source(self):
        responses = [
            json.dumps({"full_name": REPOSITORY}),
            json.dumps({"permission": "read"}),
            json.dumps({"sha": COMMIT}),
        ]

        with patch.object(
            vr, "github", side_effect=responses
        ) as github:
            self.assertEqual(vr.verify_source(self.request), [])

        self.assertEqual(github.call_count, 3)

        for call in github.call_args_list:
            self.assertEqual(
                call.kwargs["token"], "test-source-token"
            )

    def test_no_repository_access(self):
        responses = [
            json.dumps({"full_name": REPOSITORY}),
            json.dumps({"permission": "none"}),
        ]

        with patch.object(
            vr, "github", side_effect=responses
        ) as github:
            errors = vr.verify_source(self.request)

        self.assertTrue(errors)
        self.assertEqual(github.call_count, 2)

    def test_repository_mismatch(self):
        with patch.object(
            vr,
            "github",
            return_value=json.dumps({
                "full_name": "another-org/existing-app"
            }),
        ):
            self.assertTrue(vr.verify_source(self.request))

    def test_commit_mismatch(self):
        responses = [
            json.dumps({"full_name": REPOSITORY}),
            json.dumps({"permission": "write"}),
            json.dumps({"sha": "b" * 40}),
        ]

        with patch.object(
            vr, "github", side_effect=responses
        ):
            self.assertTrue(vr.verify_source(self.request))

    def test_missing_commit(self):
        responses = [
            json.dumps({"full_name": REPOSITORY}),
            json.dumps({"permission": "read"}),
            subprocess.CalledProcessError(
                1, ["gh", "api"], stderr="HTTP 404"
            ),
        ]

        with patch.object(
            vr, "github", side_effect=responses
        ):
            self.assertTrue(vr.verify_source(self.request))

    def test_api_failure(self):
        with patch.object(
            vr,
            "github",
            side_effect=subprocess.CalledProcessError(
                1, ["gh", "api"], stderr="HTTP 403"
            ),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                vr.verify_source(self.request)


class FinalisationTests(unittest.TestCase):

    def setUp(self):
        mocks = {
            "github": "",
            "report_validation": None,
            "write_outputs": None,
            "verify_source": [],
        }

        for name, value in mocks.items():
            patcher = patch.object(vr, name, return_value=value)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def test_successful_finalisation(self):
        request = service_request()

        with patch.object(vr, "get_issue", return_value=issue()):
            self.assertEqual(
                vr.finalise_request("42", request), 0
            )

        self.github.assert_called_once_with(
            "issue", "edit", "42", "--add-label", "request-valid"
        )
        self.report_validation.assert_called_once_with("42", [])
        self.write_outputs.assert_called_once_with(True, request)

    def test_failed_source_verification(self):
        self.verify_source.return_value = ["Source verification failed."]

        with patch.object(vr, "get_issue", return_value=issue()):
            vr.finalise_request("42", service_request())

        self.github.assert_not_called()
        self.report_validation.assert_called_once_with(
            "42", ["Source verification failed."]
        )
        self.write_outputs.assert_called_once_with(False, None)

    def test_edited_before_verification(self):
        updated = issue(
            content=body(Service_name="another-service")
        )

        with patch.object(vr, "get_issue", return_value=updated):
            vr.finalise_request("42", service_request())

        self.verify_source.assert_not_called()
        self.github.assert_not_called()
        self.write_outputs.assert_called_once_with(False, None)

    def test_edited_during_verification(self):
        updated = issue(
            content=body(Service_name="another-service")
        )

        with patch.object(
            vr, "get_issue", side_effect=[issue(), updated]
        ):
            vr.finalise_request("42", service_request())

        self.github.assert_not_called()
        self.report_validation.assert_not_called()
        self.write_outputs.assert_called_once_with(False, None)


class CommentTests(unittest.TestCase):

    def test_comment_deduplication(self):
        comments = [[{
            "id": 123,
            "body": "<!-- linkly-request-validation -->\nOld feedback",
            "user": {"login": "github-actions[bot]"},
        }]]

        with patch.dict(vr.os.environ, {
            "GITHUB_REPOSITORY": (
                "team-delta-golden-path/linkly-golden-path"
            ),
        }):
            with patch.object(
                vr,
                "github",
                side_effect=[json.dumps(comments), ""],
            ) as github:
                vr.report_validation("42", [])

        self.assertEqual(github.call_count, 2)

        args = github.call_args.args

        self.assertIn("PATCH", args)
        self.assertIn(
            "repos/team-delta-golden-path/"
            "linkly-golden-path/issues/comments/123",
            args,
        )
        self.assertIn(
            "Request validation passed",
            args[-1],
        )


if __name__ == "__main__":
    unittest.main()