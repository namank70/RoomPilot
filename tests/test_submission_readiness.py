import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("submission_check", ROOT / "scripts" / "check_submission.py")
submission_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(submission_check)


def test_source_and_offline_tests_do_not_make_submission_ready():
    manifest = json.loads((ROOT / "submission.example.json").read_text(encoding="utf-8"))
    result = submission_check.audit(ROOT, manifest)
    assert result["ready_for_submission"] is False
    assert not any(result["verified_bonus_evidence"].values())
    assert not result["required_evidence"]["Agentverse registration"]


def test_live_claims_without_links_and_actual_profile_still_fail():
    manifest = json.loads((ROOT / "submission.example.json").read_text(encoding="utf-8"))
    manifest["live_verified"] = {key: True for key in manifest["live_verified"]}
    manifest["team_size"] = True  # A boolean is not a valid team size.
    result = submission_check.audit(ROOT, manifest)
    assert result["ready_for_submission"] is False
    assert not result["required_evidence"]["Public GitHub repository"]
    assert not result["required_evidence"]["Primary workflow completes inside ASI:One"]
    assert not result["required_evidence"]["Team size from one to four"]


def test_submission_confirmation_alone_does_not_complete_missing_deliverables():
    manifest = json.loads((ROOT / "submission.example.json").read_text(encoding="utf-8"))
    manifest.update({"submission_confirmed": True, "all_teammates_joined": True})
    assert submission_check.audit(ROOT, manifest)["submission_complete"] is False
