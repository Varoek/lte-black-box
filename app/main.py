import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import collector, db, metrics, queries


@asynccontextmanager
async def lifespan(app):
    db.init()
    task = asyncio.create_task(collector.run())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


def dash_context():
    return {
        "cur": queries.current(),
        "tl": queries.timeline(),
        "st": queries.stats(),
        "inc": queries.incidents(),
    }


@app.get("/")
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html", dash_context())


@app.get("/partial")
async def partial(request: Request):
    return templates.TemplateResponse(request, "_dash.html", dash_context())


@app.get("/daily")
async def daily(request: Request):
    return templates.TemplateResponse(request, "daily.html", {"days": queries.daily()})


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/metrics")
async def metrics_endpoint():
    return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4")
