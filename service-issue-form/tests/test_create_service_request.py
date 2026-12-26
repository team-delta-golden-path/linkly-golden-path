import subprocess
import unittest
from unittest.mock import patch

from test_validate_request import vr

import create_service_request as csr


REQUEST = {
    "service": "link-preview",
    "team": "links",
    "language": "go",
    "requester": "developer",
    "source": None,
    "resources": {
        "queue": {
            "type": "standard",
        }
    },
}

SOURCE = {
    "type": "template",
    "repository": csr.TEMPLATE,
    "commit": "a" * 40,
    "language": "go",
}


class ConfigurationTests(unittest.TestCase):

    def test_config_path(self):
        self.assertEqual(
            csr.config_path("link-preview"),
            "terraform/services/dev/link-preview.json",
        )

    def test_reservation_branch(self):
        self.assertEqual(
            csr.reservation_branch("link-preview"),
            "service-request/link-preview",
        )

    def test_build_config(self):
        config = csr.build_config(REQUEST, "42", SOURCE)

        self.assertEqual(config["schemaVersion"], 1)
        self.assertEqual(config["service"], "link-preview")
        self.assertEqual(config["environment"], "dev")
        self.assertEqual(config["costCentre"], "links")
        self.assertEqual(config["request"]["issue"], 42)
        self.assertEqual(config["source"], SOURCE)
        self.assertEqual(config["resources"], REQUEST["resources"])

    @patch.object(csr, "api")
    def test_template_source_is_pinned(self, api):
        api.return_value = {"sha": "a" * 40}

        result = csr.resolve_source(REQUEST, "token")

        self.assertEqual(result, SOURCE)

    def test_existing_repository_source(self):
        request = {
            **REQUEST,
            "source": {
                "repository": f"{csr.ORG}/existing-app",
                "commit": "b" * 40,
            },
        }

        result = csr.resolve_source(request, None)

        self.assertEqual(result["type"], "repository")
        self.assertEqual(result["commit"], "b" * 40)


class ReservationTests(unittest.TestCase):

    def setUp(self):
        self.config = csr.build_config(
            REQUEST,
            "42",
            SOURCE,
        )

    def test_same_request_can_retry(self):
        result = csr.verify_reservation(
            self.config,
            self.config,
        )

        self.assertEqual(result, self.config)

    def test_different_issue_cannot_claim_name(self):
        existing = {
            **self.config,
            "request": {
                "issue": 99,
                "requester": "another-developer",
            },
        }

        with self.assertRaises(csr.ReservationError):
            csr.verify_reservation(self.config, existing)

    def test_changed_team_is_rejected(self):
        existing = {
            **self.config,
            "team": "analytics",
        }

        with self.assertRaises(csr.ReservationError):
            csr.verify_reservation(self.config, existing)

    def test_changed_resources_are_rejected(self):
        existing = {
            **self.config,
            "resources": {},
        }

        with self.assertRaises(csr.ReservationError):
            csr.verify_reservation(self.config, existing)

    def test_missing_configuration_is_rejected(self):
        with self.assertRaises(csr.ReservationError):
            csr.verify_reservation(self.config, None)

    def test_retry_preserves_original_template_commit(self):
        existing = {
            **self.config,
            "source": {
                **SOURCE,
                "commit": "b" * 40,
            },
        }

        result = csr.verify_reservation(
            self.config,
            existing,
        )

        self.assertEqual(
            result["source"]["commit"],
            "b" * 40,
        )

    @patch.object(csr, "read_config")
    def test_existing_service_is_rejected(self, read_config):
        read_config.return_value = self.config

        with self.assertRaises(csr.ReservationError):
            csr.create_reservation(self.config, "token")

    @patch.object(csr, "api")
    @patch.object(csr, "get_reservation")
    @patch.object(csr, "read_config")
    def test_atomic_branch_creation(
        self,
        read_config,
        get_reservation,
        api,
    ):
        read_config.return_value = None
        get_reservation.return_value = None

        api.side_effect = [
            {"object": {"sha": "base"}},
            {"tree": {"sha": "base-tree"}},
            {"sha": "blob"},
            {"sha": "tree"},
            {"sha": "new-commit"},
            {"ref": "refs/heads/service-request/link-preview"},
        ]

        result = csr.create_reservation(
            self.config,
            "token",
        )

        self.assertEqual(result, self.config)

        final_call = api.call_args

        self.assertEqual(
            final_call.kwargs["payload"],
            {
                "ref": "refs/heads/service-request/link-preview",
                "sha": "new-commit",
            },
        )

    @patch.object(csr, "api")
    @patch.object(csr, "get_reservation")
    @patch.object(csr, "read_config")
    def test_concurrent_request_cannot_steal_reservation(
        self,
        read_config,
        get_reservation,
        api,
    ):
        existing = {
            **self.config,
            "request": {
                "issue": 99,
                "requester": "another-developer",
            },
        }

        read_config.side_effect = [None, existing]

        get_reservation.side_effect = [
            None,
            {"object": {"sha": "winning-commit"}},
        ]

        api.side_effect = [
            {"object": {"sha": "base"}},
            {"tree": {"sha": "base-tree"}},
            {"sha": "blob"},
            {"sha": "tree"},
            {"sha": "new-commit"},
            subprocess.CalledProcessError(
                1,
                ["gh", "api"],
                stderr="HTTP 422: Reference already exists",
            ),
        ]

        with self.assertRaises(csr.ReservationError):
            csr.create_reservation(self.config, "token")

    @patch.object(csr, "api")
    @patch.object(csr, "get_reservation")
    @patch.object(csr, "read_config")
    def test_concurrent_retry_reuses_reservation(
        self,
        read_config,
        get_reservation,
        api,
    ):
        read_config.side_effect = [None, self.config]

        get_reservation.side_effect = [
            None,
            {"object": {"sha": "winning-commit"}},
        ]

        api.side_effect = [
            {"object": {"sha": "base"}},
            {"tree": {"sha": "base-tree"}},
            {"sha": "blob"},
            {"sha": "tree"},
            {"sha": "new-commit"},
            subprocess.CalledProcessError(
                1,
                ["gh", "api"],
                stderr="HTTP 422: Reference already exists",
            ),
        ]

        result = csr.create_reservation(
            self.config,
            "token",
        )

        self.assertEqual(result, self.config)

    @patch.object(csr, "api")
    @patch.object(csr, "get_reservation")
    @patch.object(csr, "read_config")
    def test_unexpected_api_failure_is_not_ignored(
        self,
        read_config,
        get_reservation,
        api,
    ):
        read_config.return_value = None
        get_reservation.return_value = None

        api.side_effect = subprocess.CalledProcessError(
            1,
            ["gh", "api"],
            stderr="HTTP 403: Forbidden",
        )

        with self.assertRaises(subprocess.CalledProcessError):
            csr.create_reservation(self.config, "token")


class PullRequestTests(unittest.TestCase):

    def setUp(self):
        self.config = csr.build_config(
            REQUEST,
            "42",
            SOURCE,
        )

    @patch.object(csr, "find_pull_request")
    def test_existing_open_pr_is_reused(self, find_pr):
        find_pr.return_value = {
            "state": "open",
            "number": 12,
        }

        result = csr.create_pull_request(
            self.config,
            "token",
        )

        self.assertEqual(result["number"], 12)

    @patch.object(csr, "find_pull_request")
    def test_closed_pr_requires_review(self, find_pr):
        find_pr.return_value = {
            "state": "closed",
            "number": 12,
        }

        with self.assertRaises(csr.ReservationError):
            csr.create_pull_request(self.config, "token")

    @patch.object(csr, "api")
    @patch.object(csr, "find_pull_request")
    def test_new_pr_creation(self, find_pr, api):
        find_pr.return_value = None

        api.return_value = {
            "number": 12,
            "state": "open",
        }

        result = csr.create_pull_request(
            self.config,
            "token",
        )

        self.assertEqual(result["number"], 12)

        payload = api.call_args.kwargs["payload"]

        self.assertEqual(payload["base"], "main")
        self.assertEqual(
            payload["head"],
            "service-request/link-preview",
        )


if __name__ == "__main__":
    unittest.main()