"""Run from product/ with python -m unittest discover -s tests."""
import io
import json
import os
import unittest
from unittest.mock import patch

import httpx
from docx import Document

from materials import prepare, render


JOB = dict(company="Example & Co.", title="Sales Director", gate="Review",
           description="B2B sales, SaaS and cloud experience required.")
PROFILE = dict(name="Asha Example", headline="Enterprise Sales", contact="asha@example.test",
               resume="""Asha Example
Enterprise Sales
asha@example.test
Sales Impact
• Led B2B sales for a SaaS provider and grew revenue 18%.
Experience
Example Group | 2022 to present
Managed regional accounts in APAC.
Education
BA, Example University""")


def response(payload):
    return httpx.Response(200, request=httpx.Request("POST", "https://example.test/"), json=payload)


def simulated(**changes):
    review = dict(scores={
        k: {"points": n, "lines": [5]}
        for k, n in dict(responsibilities=21, seniority=15, industry=14,
                         leadership=11, commercial=13, practical=8).items()
    }, summary="The role’s SaaS sales focus is supported.", lines=[5],
        gaps=["Verify regional scope."], interest="I’m interested in leading the sales team.")
    review.update(changes)
    return response({"status": "completed", "output": [{"type": "reasoning"},
                     {"type": "message", "content": [{"type": "output_text", "text": json.dumps(review)}]}]})


class Materials(unittest.TestCase):
    @patch("materials.httpx.post")
    def test_local_draft_never_calls_model(self, post):
        pack = prepare(JOB, PROFILE)
        post.assert_not_called()
        self.assertEqual(pack["score"], 75)
        self.assertEqual(pack["method"], "Keyword coverage")
        self.assertTrue(pack["evidence"][0].startswith("Line 5"))
        self.assertIn(pack["highlights"][0], PROFILE["resume"])
        self.assertIn(pack["highlights"][0], pack["letter"])
        self.assertNotIn("cloud", pack["letter"])
        self.assertNotIn("Co..", pack["letter"])
        self.assertTrue(any("cloud" in g for g in pack["gaps"]))
        self.assertTrue(any("eligibility" in g for g in pack["gaps"]))

    def test_unknown_fit_is_not_zero(self):
        self.assertIsNone(prepare(dict(JOB, description=""), PROFILE)["score"])

    def test_empty_profile(self):
        for field in ("resume", "name"):
            with self.assertRaises(ValueError):
                prepare(JOB, dict(PROFILE, **{field: ""}))

    def test_dense_resume_preserves_complete_history(self):
        lines = [f"Managed a regional sales team for employer {i}." for i in range(60)]
        profile = dict(PROFILE, resume="\n".join(lines))
        pack = prepare(JOB, profile)
        binary = render(JOB, profile, pack, "resume.docx")
        output = [p.text for p in Document(io.BytesIO(binary)).paragraphs]
        self.assertEqual(output[-len(lines):], lines)
        self.assertTrue(render(JOB, profile, pack, "resume.pdf").startswith(b"%PDF-"))

    def test_downloads(self):
        pack = prepare(JOB, PROFILE)
        for document in ("letter", "resume"):
            binary = render(JOB, PROFILE, pack, document + ".docx")
            text = "\n".join(p.text for p in Document(io.BytesIO(binary)).paragraphs)
            self.assertIn(JOB["title"], text)
            self.assertIn(JOB["company"], text)
            self.assertIn("grew revenue 18%", text)
            self.assertIn(PROFILE["contact"], text)
            self.assertNotIn("cloud", text)
            if document == "resume":
                self.assertEqual(text.count(PROFILE["contact"]), 1)
                self.assertLess(text.index("Sales Impact"), text.index("Education"))
            self.assertTrue(render(JOB, PROFILE, pack, document + ".pdf").startswith(b"%PDF-"))
        with self.assertRaises(ValueError):
            render(JOB, PROFILE, pack, "draft.exe")


@patch.dict(os.environ, {"OPENAI_API_KEY": "test-only", "OPENAI_MODEL": "test-model"})
@patch("materials.httpx.post")
class OptionalAI(unittest.TestCase):
    def test_no_accidental_activation(self, post):
        for setting in (False, "false", "true", 1, None):
            prepare(JOB, PROFILE, setting)
        post.assert_not_called()

    def test_ai_scoring_and_minimal_payload(self, post):
        post.return_value = simulated()
        draft = prepare(JOB, PROFILE, use_ai=True)
        self.assertEqual(draft["score"], 82)
        self.assertEqual(draft["method"], "AI estimate")
        self.assertEqual(len(draft["evidence"]), 1)
        self.assertIn("I’m interested in leading", draft["letter"])
        kwargs = post.call_args.kwargs
        self.assertFalse(kwargs["follow_redirects"])
        body = kwargs["json"]
        self.assertFalse(body["store"])
        self.assertTrue(body["text"]["format"]["strict"])
        self.assertNotIn("test-only", str(body))
        self.assertNotIn(PROFILE["name"], body["input"])
        self.assertNotIn(PROFILE["contact"], body["input"])
        self.assertEqual(json.loads(body["input"])["resume_lines"]["5"], PROFILE["resume"].splitlines()[4])

    def test_bad_response_blocked(self, post):
        for body in [response({"status": "incomplete"}),
                     response({"status": "completed", "output": [{"content": [{"type": "refusal"}]}]}),
                     simulated(lines=[999]), simulated(lines=[True]), simulated(scores={}),
                     simulated(gaps="unexpected"), simulated(summary="")]:
            post.return_value = body
            with self.assertRaises(ValueError):
                prepare(JOB, PROFILE, True)

    def test_out_of_range_or_unsupported_scores_rejected(self, post):
        for points, ids in ((-1, [5]), (26, [5]), (True, [5]), (1, []), (1, [999])):
            data = simulated().json()
            part = data["output"][1]["content"][0]
            review = json.loads(part["text"])
            review["scores"]["responsibilities"] = {"points": points, "lines": ids}
            part["text"] = json.dumps(review)
            post.return_value = response(data)
            with self.assertRaises(ValueError):
                prepare(JOB, PROFILE, True)

    def test_unfounded_numeric_claim_removed(self, post):
        post.return_value = simulated(interest="I sold $50 million of software.")
        self.assertNotIn("million", prepare(JOB, PROFILE, True)["letter"])

    def test_api_error_sanitized(self, post):
        post.side_effect = httpx.ConnectError("test-only")
        with self.assertRaises(ValueError) as info:
            prepare(JOB, PROFILE, True)
        self.assertNotIn("test-only", str(info.exception))

    def test_no_description_or_no_key_stops_before_request(self, post):
        with self.assertRaises(ValueError):
            prepare(dict(JOB, description=""), PROFILE, True)
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), self.assertRaises(ValueError):
            prepare(JOB, PROFILE, True)
        post.assert_not_called()
