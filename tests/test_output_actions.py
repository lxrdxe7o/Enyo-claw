import pytest

from app.output_actions import dispatch


pytestmark = pytest.mark.asyncio


class _Recorder:
    def __init__(self):
        self.called: list = []

    async def comment(self, repo, pr, *, body):
        self.called.append(("comment", repo, pr, body))

    async def add_label(self, repo, pr, label):
        self.called.append(("label", repo, pr, label))

    async def request_review(self, repo, pr, reviewers):
        self.called.append(("review", repo, pr, tuple(reviewers)))

    async def status_set(self, repo, sha, *, state, description, context):
        self.called.append(("status", repo, sha, state, description, context))


async def test_critical_security_blocks_merge():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "CRITICAL",
                     "findings": [{"line": 1, "description": "secret", "severity": "CRITICAL"}]},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": ["size/M"], "reviewers": []},
    }

    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)

    kinds = [c[0] for c in rec.called]
    assert "comment" in kinds
    assert ("status", "o/r", "sha", "failure",
            "1 CRITICAL finding(s)", "openclaw/security") in rec.called


async def test_breaking_change_label_added():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": [{"file": "a.py", "symbol": "x",
                                              "kind": "removed", "note": ""}]},
        "regression": {"new_failures": []},
        "triage": {"labels": ["size/S"], "reviewers": []},
    }
    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)
    assert ("label", "o/r", 1, "breaking-change") in rec.called


async def test_triage_labels_and_reviewers_applied():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": ["size/M", "needs-review"], "reviewers": ["bob"]},
    }
    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)

    assert ("label", "o/r", 1, "size/M") in rec.called
    assert ("label", "o/r", 1, "needs-review") in rec.called
    assert ("review", "o/r", 1, ("bob",)) in rec.called


async def test_clean_run_only_comments_summary():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": [], "reviewers": []},
    }
    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)
    kinds = [c[0] for c in rec.called]
    assert kinds.count("comment") == 1
    assert "status" not in kinds
    assert "label" not in kinds
    assert "review" not in kinds
