"""Embedded Xbox cloud service. No external Bridge executable or listener required."""
from pathlib import Path
from xsave_bridge.auth.session import load_session, clear_session, finish_xbox_app_login
from xsave_bridge.broker.manager import close_broker, start_discovery_broker, ensure_broker
from xsave_bridge.broker.windows import BrokerError, broker_supported, try_open_xbox_app
from xsave_bridge.cloud.download import download_title
from xsave_bridge.cloud.titlehub import fetch_title_history
from xsave_bridge.cloud.upload import preview_upload_changes, upload_title_dir
from xsave_bridge.jobs import JobRunner
from host.xbox import DOWNLOADS, TITLE_IDS

JOBS = JobRunner()
# Separate saved connection; older Bridge downloads remain available locally.
SESSION = DOWNLOADS.parent / "studio-session.json"


def session_status():
    session = load_session(SESSION)
    return {"signed_in": bool(session), "profile": session.public_profile() if session else None,
            "broker_supported": broker_supported()}


def require_session():
    session = load_session(SESSION)
    if not session:
        raise ValueError("Connect your Xbox account first.")
    return session


def connect():
    assert_idle()
    if not broker_supported():
        raise ValueError("Connecting to Xbox needs Windows and the Xbox app.")
    def work(job):
        close_broker()
        broker = start_discovery_broker(on_progress=lambda stage: job.note(str(stage)))
        if not broker.xuid:
            raise BrokerError("Xbox app returned no account. Sign in and try again.")
        session = finish_xbox_app_login(xuid=broker.xuid, gamertag=broker.gamertag, path=SESSION)
        return {"profile": session.public_profile()}
    return {"job": JOBS.start("connect", work).id}


def disconnect():
    assert_idle()
    close_broker()
    clear_session(SESSION)
    return session_status()


def assert_idle():
    job = JOBS.current()
    if job and job.status in ("queued", "running"):
        raise ValueError("Wait for the active Xbox task to finish.")


def job_status(job_id, kind):
    job = JOBS.current()
    if not job or job.id != job_id or job.kind != kind:
        raise ValueError("That Xbox task has finished or stopped. Check your downloads before you try again.")
    counters = {}
    if kind == "download" and job.status == "running":
        for entry in reversed(job.progress):
            if entry["message"] == "container":
                data = entry["data"]
                counters = {"container": data["index"] + 1, "total": data["total"]}
                break
    return {**counters, "status": job.status, "error": friendly_error(job.error), "message": job.message,
            "result": job.result or {}}


def friendly_error(message):
    if not message:
        return None
    lowered = message.lower()
    if "account mismatch" in lowered or "account changed" in lowered:
        return "Xbox account changed. Sign into the Xbox app with the intended account, then Connect again."
    if "http 404" in lowered and ("2005" in message or "requested data was not found" in lowered):
        return "No cloud save found for this account and game. Launch and sync the game, then retry."
    if "pipe" in lowered or "timed out" in lowered or "timeout" in lowered:
        return "Connection interrupted. Check the Xbox app account and network. Check cloud sync before retrying any upload."
    return message


def download(title_id):
    if title_id not in TITLE_IDS.values():
        raise ValueError("Choose a supported Borderlands game.")
    session = require_session()
    def work(job):
        import httpx
        with httpx.Client(timeout=120, follow_redirects=True) as http:
            job.note("Finding the game on your Xbox account")
            for attempt in range(2):
                broker = ensure_broker("00000000-0000-0000-0000-000000000000", xuid=session.xuid)
                try:
                    titles = fetch_title_history(http, xuid=session.xuid, broker=broker)
                    break
                except Exception as exc:
                    close_broker(expected=broker)
                    if attempt or "pipe" not in str(exc).lower():
                        raise
            title = next((t.to_public() for t in titles if str(t.to_public().get("title_id")) == title_id), None)
            if not title or not title.get("scid") or not title.get("pfn"):
                raise ValueError("This game isn't on the connected Xbox account.")
            root = download_title(session, title_id=title_id, title_name=title["name"],
                                  scid=title["scid"], pfn=title["pfn"], client=http, progress=job.note)
            return {"path": str(root)}
    return {"job": JOBS.start("download", work).id}


def upload(root: Path, reviewed, review_fn):
    session = require_session()
    def work(job):
        # Check again inside the background worker before any network writes.
        current = require_session()
        if (str(current.xuid) != str(session.xuid) or
                str(current.xuid) != str(reviewed.get("owner")) or
                review_fn(root) != reviewed):
            raise ValueError("Account or files changed. Review the upload again.")
        return upload_title_dir(current, root, progress=job.note)
    return {"job": JOBS.start("upload", work).id}


__vss_component__ = "VaultSaveStudio/transfer/1/69a457833d7848a8862adace3337be47"
