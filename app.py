"""Local development console. The deployed workflow lives inside ASI:One.

This console runs the same eight agent responsibilities sequentially in one process;
agent.py deploys them as eight independent uAgents with actual message exchange.
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from roompilot_core import Settings, authorize, normalize_image, recover, run_specialist, safe_download, select_products
from roompilot_models import Brief, Job, RoomPilotError, money_to_cents

ROOT = Path(__file__).resolve().parent
VAR = ROOT / "var"
MEDIA = VAR / "media"
MEDIA.mkdir(parents=True, exist_ok=True)
load_dotenv(ROOT / ".env")
app = FastAPI(title="RoomPilot", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
DB_LOCK = threading.RLock()
TASKS: dict[str, asyncio.Task] = {}
PIPELINE = ("analyst", "stylist", "scout", "budget", "reviewer", "visualizer")


def connect():
    connection = sqlite3.connect(VAR / "roompilot.db")
    connection.execute("CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    connection.execute("CREATE TABLE IF NOT EXISTS counters(day TEXT PRIMARY KEY, jobs INTEGER NOT NULL)")
    return connection


def save(job: Job):
    with DB_LOCK, connect() as connection:
        connection.execute("INSERT OR REPLACE INTO jobs VALUES (?,?)", (job.id, job.model_dump_json()))


def get_job(job_id: str) -> Job:
    with DB_LOCK, connect() as connection:
        row = connection.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Design not found.")
    return Job.model_validate_json(row[0])


def authenticate(code: str | None):
    authorize(code or "", Settings.from_env())


def daily_reservation(settings: Settings):
    day = datetime.now(timezone.utc).date().isoformat()
    with DB_LOCK, connect() as connection:
        row = connection.execute("SELECT jobs FROM counters WHERE day=?", (day,)).fetchone()
        count = row[0] if row else 0
        if count >= settings.max_jobs:
            raise RoomPilotError("daily_limit", "Today's design limit is reached. Existing designs remain available.")
        connection.execute("INSERT OR REPLACE INTO counters VALUES (?,?)", (day, count + 1))


async def load_image(ref: dict):
    if ref.get("local_id"):
        filename = ref["local_id"]
        if Path(filename).name != filename:
            raise RoomPilotError("invalid_image", "Invalid saved photo.")
        path = MEDIA / filename
        if not path.is_file():
            raise RoomPilotError("missing_image", "Upload your kitchen photo again.")
        return normalize_image(path.read_bytes())
    data, _, _ = await safe_download(ref.get("url", ""))
    return normalize_image(data)


async def publish_image(data: bytes, mime: str, job: Job):
    name = uuid4().hex + ".jpg"
    (MEDIA / name).write_bytes(data)
    return {"url": "/media/" + name}


def public_job(job: Job):
    data = job.model_dump()
    data["original_url"] = "/media/" + job.image_ref["local_id"] if job.image_ref.get("local_id") else job.image_ref.get("url")
    data.pop("owner", None)
    data.pop("processed", None)
    data.pop("payment_demo", None)
    return data


async def run_steps(job_id: str, roles: tuple[str, ...], options=None):
    job = get_job(job_id)
    role = "concierge"
    try:
        for role in roles:
            job.status = "running:" + role
            job.record("concierge", "Handed the task to " + role + ".")
            save(job)
            await run_specialist(role, job, Settings.from_env(), save, load_image, publish_image, options=options)
        save(job)
    except RoomPilotError as error:
        # Same recovery policy as the separately hosted Recovery Agent.
        recover(job, role, error)
        save(job)
    except Exception:
        recover(job, role, RoomPilotError("unexpected_error", "This step could not finish. Your design is saved; check the service configuration.", True))
        save(job)
    finally:
        TASKS.pop(job_id, None)


def schedule(job_id: str, roles: tuple[str, ...], options=None):
    if job_id in TASKS and not TASKS[job_id].done():
        raise RoomPilotError("busy", "This design is already being processed.")
    TASKS[job_id] = asyncio.create_task(run_steps(job_id, roles, options))


@app.exception_handler(RoomPilotError)
async def roompilot_error(request, error):
    status = 403 if error.code == "access_denied" else 409 if error.code == "busy" else 400
    return JSONResponse(status_code=status, content={"error": error.code, "message": error.message})


@app.get("/")
async def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/api/status")
async def status():
    return Settings.from_env().public_status()


@app.get("/media/{filename}")
async def media(filename: str, x_roompilot_code: str | None = Header(default=None)):
    # Random 128-bit filenames are bearer links for images used by <img> tags.
    if not __import__("re").fullmatch(r"[0-9a-f]{32}\.jpg", filename):
        raise HTTPException(404)
    path = MEDIA / filename
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@app.get("/api/jobs")
async def list_jobs(x_roompilot_code: str | None = Header(default=None)):
    authenticate(x_roompilot_code)
    with DB_LOCK, connect() as connection:
        rows = connection.execute("SELECT data FROM jobs ORDER BY rowid DESC LIMIT 10").fetchall()
    return [public_job(Job.model_validate_json(row[0])) for row in rows]


@app.post("/api/jobs")
async def create_job(photo: UploadFile = File(...), style: str = Form("Warm minimal"), budget_usd: str = Form("3000"),
    notes: str = Form("Keep my room layout."), categories: str = Form("oven,microwave,sink"), x_roompilot_code: str | None = Header(default=None)):
    authenticate(x_roompilot_code)
    data = await photo.read(12 * 1024 * 1024 + 1)
    image, mime = normalize_image(data)
    try:
        brief = Brief(style=style, budget_cents=money_to_cents(budget_usd), notes=notes, categories=[c.strip() for c in categories.split(",") if c.strip()])
    except ValueError:
        raise RoomPilotError("invalid_brief", "Enter a budget from $100 to $100,000 and choose valid appliance categories.") from None
    daily_reservation(Settings.from_env())
    filename = uuid4().hex + ".jpg"
    (MEDIA / filename).write_bytes(image)
    job = Job(id=uuid4().hex, owner="local-demo", brief=brief, image_ref={"local_id": filename})
    job.record("concierge", "Saved the kitchen photo and design request.")
    save(job)
    schedule(job.id, PIPELINE)
    return public_job(job)


@app.get("/api/jobs/{job_id}")
async def job_status(job_id: str, x_roompilot_code: str | None = Header(default=None)):
    authenticate(x_roompilot_code)
    return public_job(get_job(job_id))


class Action(BaseModel):
    action: str
    product_ids: list[str] = Field(default_factory=list)
    fingerprint: str = ""
    confirmed: bool = False


@app.post("/api/jobs/{job_id}/action")
async def action(job_id: str, payload: Action, x_roompilot_code: str | None = Header(default=None)):
    authenticate(x_roompilot_code)
    if job_id in TASKS and not TASKS[job_id].done():
        raise RoomPilotError("busy", "This design is already processing a step.")
    job = get_job(job_id)
    if payload.action == "select":
        select_products(job, payload.product_ids)
        save(job)
    elif payload.action == "preview":
        if payload.fingerprint != job.fingerprint() or not payload.confirmed:
            raise RoomPilotError("approval_required", "Approve the current product selection before checking retailer photos.")
        schedule(job.id, ("visualizer",))
    elif payload.action == "cart":
        schedule(job.id, ("cart",), {"fingerprint": payload.fingerprint, "confirmed": payload.confirmed})
    elif payload.action == "retry":
        if not payload.confirmed or not job.errors:
            raise RoomPilotError("approval_required", "Confirm before retrying a failed step.")
        role = job.errors[-1]["role"]
        # Never turn a retry button into cart approval or duplicate image spend.
        if role in PIPELINE:
            schedule(job.id, PIPELINE[PIPELINE.index(role):])
        else:
            raise RoomPilotError("explicit_action_required", "Use the dedicated save-cart button to retry that action.")
    else:
        raise RoomPilotError("unknown_action", "Choose an available action.")
    return public_job(job)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
