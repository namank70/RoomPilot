"""Package explicit source paths. Never include .env, photos, logs, or identities."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parent.parent
destination = root / "dist" / "RoomPilot_Source.zip"
destination.parent.mkdir(exist_ok=True)
files = [root / p for p in ("README.md", "DEPLOY_AGENTVERSE.md", "AGENT_PROFILE.md", "requirements.txt", ".gitignore", ".env.example",
    "roompilot_models.py", "roompilot_core.py", "roompilot_cards.py", "roompilot_payments.py", "agent.py", "app.py", "Start-RoomPilot.cmd",
    "REQUIREMENTS_AUDIT.md", "DEMO_SCRIPT.md", "UPDATE_HOSTED.md", "submission.example.json")]
for folder, patterns in (("web", ("*.html", "*.css", "*.js")), ("scripts", ("*.py", "*.ps1", "*.mjs")), ("tests", ("*.py",)), ("dist/agentverse", ("*.py", "*.md", "*.txt"))):
    for pattern in patterns:
        files += list((root / folder).rglob(pattern))
with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
    for path in sorted(set(files)):
        archive.write(path, "RoomPilot/" + path.relative_to(root).as_posix())
with ZipFile(destination) as archive:
    assert archive.testzip() is None
    assert all(Path(p).name not in {".env", "private_keys.json"} for p in archive.namelist())
    assert not any(Path(p).name.startswith(".secrets") or "/.avctl/" in p for p in archive.namelist())
    assert not any("/var/" in p or "/.venv/" in p for p in archive.namelist())
print(f"Source archive ready: {destination.name} ({destination.stat().st_size:,} bytes; {len(files)} source files).")
