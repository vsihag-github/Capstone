"""Shared web plumbing for the two programs: one base template (with the footer) and one factory for each program's app.

Both programs bind to 127.0.0.1 only (the launcher sees to that). Templates auto-escape; text from models, documents and
feedback is shown as text, never as markup. No CDN is used at run time, so the built-in API docs pages (which load
scripts from one) are switched off.
"""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from rca.core.config import get_settings
from rca.core.constants import FOOTER_TEXT
from rca.core.logging import setup_logging

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).resolve().parents[1] / "console" / "static"  # the built CSS and vendored scripts


def make_templates(*extra_dirs: Path) -> Jinja2Templates:
    """Templates from the given folders first, then the shared base. Autoescape is on for .html files."""
    templates = Jinja2Templates(directory=[*map(str, extra_dirs), str(TEMPLATES_DIR)])
    templates.env.globals["footer_text"] = FOOTER_TEXT
    return templates


def create_program_app(
    program: str,
    heading: str,
    blurb: str,
    banner: Callable[[], str | None] = lambda: None,
    run: Callable[[FastAPI], AbstractAsyncContextManager] | None = None,
) -> FastAPI:
    """An app with a home page that says which program it is, GET /healthz, and the static files. Steps add routes.

    `run(app)` is an async context manager the program gives to open its databases and start its background tasks."""
    templates = make_templates()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        setup_logging(get_settings().log_dir, program, secrets=lambda: get_settings().secret_values)
        if run is None:
            yield
        else:
            async with run(app):
                yield

    app = FastAPI(title=f"rca {program}", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC_DIR, check_dir=False), name="static")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "program": program}

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        context = {"program": program, "heading": heading, "blurb": blurb, "banner": banner()}
        return templates.TemplateResponse(request, "home.html", context)

    return app
