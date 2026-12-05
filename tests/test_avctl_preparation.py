from pathlib import Path

from dotenv import dotenv_values

from scripts.prepare_avctl import prepare_workspace, role_secrets
from scripts.wire_agentverse import apply_plan


ADDRESS = "agent1qv9sfr6smrt2ptrchx726r480cw852y8kqkkrxk3v88mhhw50cktgwlgtvr"


def test_role_secrets_limit_credential_distribution_and_disable_spending():
    config = {"CONCIERGE_ADDRESS": ADDRESS, "ANTHROPIC_API_KEY": "claude-test-secret",
        "AGENTVERSE_API_KEY": "storage-test-secret", "GEMINI_API_KEY": "image-test-secret",
        "ROOMPILOT_ACCESS_CODE": "private-demo", "STRIPE_SECRET_KEY": "sk_test_private",
        "ENABLE_PAID_CALLS": "true", "ENABLE_PAYMENT_DEMO": "true"}
    for role in ("analyst", "stylist", "scout", "budget", "reviewer", "visualizer", "cart", "recovery"):
        values = role_secrets(role, config)
        assert values["ENABLE_PAID_CALLS"] == "false" and values["ENABLE_PAYMENT_DEMO"] == "false"
        assert ("ANTHROPIC_API_KEY" in values) == (role in {"analyst", "stylist", "scout"})
        assert "AGENTVERSE_API_KEY" not in values
        assert "GEMINI_API_KEY" not in values
        assert "STRIPE_SECRET_KEY" not in values and "ROOMPILOT_ACCESS_CODE" not in values


def test_workspace_preserves_initialized_addresses_and_keeps_secrets_out_of_env(tmp_path):
    root = Path(__file__).resolve().parent.parent
    (tmp_path / ".env.example").write_text("CONCIERGE_ADDRESS=" + ADDRESS + "\n", encoding="utf-8")
    (tmp_path / ".env").write_text('ANTHROPIC_API_KEY="private-claude-secret"\n', encoding="utf-8")
    import shutil
    for filename in ("agent.py", "roompilot_models.py", "roompilot_core.py", "roompilot_cards.py", "roompilot_payments.py"):
        shutil.copy2(root / filename, tmp_path / filename)
    shutil.copytree(root / "dist/agentverse", tmp_path / "dist/agentverse")
    workspace = prepare_workspace(tmp_path)
    assert len(list(workspace.iterdir())) == 7
    assert not (workspace / "concierge").exists()
    cli_config = workspace / ".avctl/config.toml"
    cli_config.parent.mkdir()
    cli_config.write_text('address = "existing-agent"\n', encoding="utf-8")
    prepare_workspace(tmp_path)
    assert cli_config.read_text(encoding="utf-8") == 'address = "existing-agent"\n'
    assert dotenv_values(workspace / "analyst/.secrets")["ANTHROPIC_API_KEY"] == "private-claude-secret"
    assert "private-claude-secret" not in (workspace / "analyst/.env").read_text(encoding="utf-8")
    assert "private-claude-secret" not in (workspace / "budget/.secrets").read_text(encoding="utf-8")


def test_wiring_uses_stdin_for_keys_and_checks_names_without_logging_values(capsys):
    import json
    calls = []
    values = {"AGENT_ROLE": "analyst", "ANTHROPIC_API_KEY": "private-provider-key"}
    def run(cli, args, *, input=None):
        calls.append((args, input))
        if args[:2] == ["agent", "list"]:
            return json.dumps([{"address": ADDRESS}])
        if args[:3] == ["hosting", "secret", "list"]:
            return json.dumps({"secrets": list(values)})
        return ""
    apply_plan("avctl", [{"role":"analyst", "address":ADDRESS, "values":values}], run=run)
    assert any(input == "private-provider-key" for _, input in calls)
    assert all("private-provider-key" not in " ".join(args) for args, _ in calls)
    assert "private-provider-key" not in capsys.readouterr().out


def test_wiring_rejects_unowned_targets_before_setting_any_secret():
    import pytest
    calls = []
    def run(cli, args, *, input=None):
        calls.append(args)
        return "[]"
    with pytest.raises(ValueError, match="not owned"):
        apply_plan("avctl", [{"role":"analyst", "address":ADDRESS, "values":{"ANTHROPIC_API_KEY":"private-key"}}], run=run)
    assert len(calls) == 1 and calls[0][:2] == ["agent", "list"]
