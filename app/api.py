import os
import secrets
import tempfile
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .config import Config, JobError, MAX_BYTES, STEMS, SUFFIXES
from .jobs import Jobs
from .storage import Local, storage


class NewJob(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    size: int = Field(gt=0, le=MAX_BYTES)


def create_app(cfg=None):
    cfg = cfg or Config.load()
    jobs = Jobs(cfg.data)
    objects = storage(cfg)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(JobError)
    async def job_error(request, exc):
        return JSONResponse({"code": exc.code}, status_code=exc.status)

    @app.middleware("http")
    async def protect(request, call_next):
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and request.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"code": "NOT_FOUND"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    def owned(request, jid):
        return jobs.owned(jid, request.cookies.get("svr_session", ""))

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/jobs", status_code=201)
    def create(body: NewJob, request: Request, response: Response):
        name = Path(body.filename.replace(chr(92), "/")).name
        if Path(name).suffix.lower() not in SUFFIXES or any(ord(c) < 32 for c in name):
            raise JobError("FORMAT")
        owner = request.cookies.get("svr_session") or secrets.token_urlsafe(32)
        jid = jobs.create(
            owner, request.client.host if request.client else "unknown", name, body.size
        )
        response.set_cookie(
            "svr_session",
            owner,
            max_age=172800,
            httponly=True,
            secure=cfg.secure_cookie,
            samesite="strict",
        )
        try:
            ticket = objects.ticket({"id": jid, "size": body.size})
        except Exception:
            jobs.abandon(jid)
            raise
        return {"id": jid, "upload": ticket}

    @app.put("/api/jobs/{jid}/upload", status_code=204)
    async def upload(jid: str, request: Request):
        row = await run_in_threadpool(owned, request, jid)
        if not isinstance(objects, Local) or row["state"] != "uploading":
            raise JobError("INVALID_STATE", 409)
        directory = objects.root / jid
        directory.mkdir(exist_ok=True)
        count = 0
        with tempfile.NamedTemporaryFile(dir=directory) as tmp:
            async for chunk in request.stream():
                count += len(chunk)
                if count > row["size"]:
                    raise JobError("SIZE", 413)
                await run_in_threadpool(tmp.write, chunk)
            if count != row["size"]:
                raise JobError("SIZE")
            tmp.flush()
            try:
                os.link(tmp.name, directory / "input")
            except FileExistsError:
                raise JobError("INVALID_STATE", 409)
        return Response(status_code=204)

    @app.post("/api/jobs/{jid}/submit")
    def submit(jid: str, request: Request):
        row = owned(request, jid)
        if row["state"] == "uploading":
            size, version = objects.inspect(jid + "/input")
            if size != row["size"]:
                raise JobError("SIZE")
            jobs.submit(jid, version)
        return {"id": jid}

    @app.delete("/api/jobs/{jid}", status_code=204)
    def abandon(jid: str, request: Request):
        owned(request, jid)
        jobs.abandon(jid)
        return Response(status_code=204)

    @app.get("/api/jobs/{jid}")
    def state(jid: str, request: Request):
        row = owned(request, jid)
        return {
            **{
                key: row[key]
                for key in ("id", "filename", "state", "progress", "error", "expires")
            },
            "ahead": jobs.ahead(row) if row["state"] == "queued" else 0,
        }

    @app.get("/api/jobs/{jid}/files/{stem}")
    def file(
        jid: str,
        stem: Literal["vocals", "instrumental"],
        request: Request,
        use: Literal["preview", "download"] = "preview",
        lang: Literal["en", "zh"] = "en",
    ):
        row = owned(request, jid)
        if row["state"] != "done":
            raise JobError("INVALID_STATE", 409)
        preview = use == "preview"
        ext = "mp3" if preview else "wav"
        key = f"{jid}/a{row['attempt']}/{stem}.{ext}"
        label = stem if lang == "en" else dict(zip(STEMS, ("人声", "伴奏")))[stem]
        filename = f"{Path(row['filename']).stem}-{label}.{ext}"
        if isinstance(objects, Local):
            return FileResponse(
                objects.root / key,
                media_type="audio/mpeg" if preview else "audio/wav",
                filename=filename,
                content_disposition_type="inline" if preview else "attachment",
            )
        return RedirectResponse(
            objects.url(
                key,
                filename,
                preview,
                max(1, min(600, int(row["expires"] - time.time()))),
            )
        )

    return app
