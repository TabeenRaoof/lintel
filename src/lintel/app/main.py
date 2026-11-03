"""
The FastAPI application.

    uv run uvicorn lintel.app.main:create_app --factory --reload

create_app() takes its settings and checker as arguments so tests can pass a fake checker and a
temporary database.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from lintel.app import api_applicant, api_caseworker
from lintel.app.batch import purge_expired_batches
from lintel.app.config import Settings, get_settings
from lintel.app.db import Base, make_engine, make_session_factory, session_dependency
from lintel.evaluation.backends import make_verifier
from lintel.verification.contract import Verifier
from lintel.verification.pages import make_page_classifier

FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
PURGE_EVERY_SECONDS = 60 * 60

log = logging.getLogger(__name__)


@dataclass
class AppState:
    settings: Settings
    fast_verifier: Verifier
    page_classifier: object  # sorts the pages of a batch upload (decision 62)


def create_app(
    settings: Settings | None = None,
    fast_verifier: Verifier | None = None,
    create_tables: bool | None = None,
    page_classifier=None,
) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)
    # Quick local runs on SQLite create the tables directly; Postgres uses Alembic migrations.
    if create_tables is None:
        create_tables = settings.database_url.startswith("sqlite")
    if create_tables:
        Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)
    get_db = session_dependency(session_factory)

    def purge_batches() -> None:
        try:
            with session_factory() as db:
                deleted = purge_expired_batches(db, settings.storage_dir, settings.batch_keep_days)
            if deleted:
                log.info("Deleted %d batch uploads nobody confirmed", deleted)
        except Exception:
            log.exception("Couldn't delete expired batch uploads")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Batches nobody confirmed are deleted after batch_keep_days (decision 66): once at
        # startup, then every hour while the app runs.
        await asyncio.to_thread(purge_batches)

        async def every_hour():
            while True:
                await asyncio.sleep(PURGE_EVERY_SECONDS)
                await asyncio.to_thread(purge_batches)

        task = asyncio.create_task(every_hour())
        yield
        task.cancel()

    app = FastAPI(
        title="Lintel", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan
    )
    app.state.lintel = AppState(
        settings,
        fast_verifier or make_verifier(settings.fast_backend),
        page_classifier
        or make_page_classifier(
            settings.batch_backend, settings.ollama_url, settings.ollama_api_key
        ),
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie="lintel_session",
        same_site="lax",
        https_only=settings.cookie_secure,
        max_age=8 * 60 * 60,  # a working day
    )

    def get_state(request: Request) -> AppState:
        return request.app.state.lintel

    app.include_router(api_applicant.build_router(get_db, get_state))
    app.include_router(api_caseworker.build_router(get_db, get_state))

    @app.get("/api/health")
    def health():
        return {"ok": True, "fast_backend": settings.fast_backend}

    # Serve the built React app, with every non-API path falling back to index.html (so
    # /apply/<token> and /caseworker/... work when opened directly).
    if FRONTEND_DIST.exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404, "Not found.")  # an unknown API URL, not a page
            candidate = (FRONTEND_DIST / path).resolve()
            if path and candidate.is_file() and FRONTEND_DIST in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app
