import re
import unittest

from test_validate_request import FORM, check, vr

import create_service_request as csr


class StartingPointTests(unittest.TestCase):

    def test_go_and_python(self):
        for start, language in vr.LANGUAGES.items():
            request, errors = check(Starting_point=start)
            self.assertEqual(errors, [])
            self.assertEqual(request["language"], language)

    def test_wrong_answers(self):
        repo, commit = f"{vr.ORG}/code", "a" * 40

        self.assertTrue(check(Starting_point="Rust")[1])
        self.assertTrue(check(Starting_point="_No response_")[1])
        self.assertTrue(check(Starting_point=vr.OWN_CODE)[1])
        self.assertTrue(check(Source_repository=repo, Source_commit=commit)[1])

    def test_form_has_the_same_choices(self):
        block = FORM.split("id: starting-point\n", 1)[1].split("\n  - type:", 1)[0]
        choices = re.findall(r"^        - (.+)$", block, re.MULTILINE)
        self.assertEqual(choices, [*vr.LANGUAGES, vr.OWN_CODE])

    def test_language_cannot_change(self):
        go = {
            "team": "links",
            "request": {"issue": 1, "requester": "developer"},
            "source": {"type": "template", "language": "go"},
        }
        python = {**go, "source": {"type": "template", "language": "python"}}

        with self.assertRaises(csr.ReservationError):
            csr.verify_reservation(python, go)


if __name__ == "__main__":
    unittest.main()
