"""FastAPI service: manage the watch list, trigger scans, read reports."""

from __future__ import annotations

import os

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, HttpUrl

from .agent import SiteWatchAgent
from .analysis import analyse
from .classifier import PopupIndex
from .store import Store

app = FastAPI(title="SiteWatch", version="0.1.0")
_state: dict = {}


def get_agent() -> SiteWatchAgent:
    if "agent" not in _state:
        _state["agent"] = SiteWatchAgent(Store(os.environ.get("SITEWATCH_DB", "sitewatch.db")))
    return _state["agent"]


class SiteIn(BaseModel):
    url: HttpUrl


class ClassifyIn(BaseModel):
    text: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/sites", status_code=201)
def add_site(body: SiteIn, agent: SiteWatchAgent = Depends(get_agent)) -> dict:
    site_id = agent.store.add_site(str(body.url))
    return agent.store.site(site_id)


@app.get("/sites")
def list_sites(agent: SiteWatchAgent = Depends(get_agent)) -> list[dict]:
    return agent.store.sites()


@app.post("/sites/{site_id}/scan")
def scan_site(site_id: int, agent: SiteWatchAgent = Depends(get_agent)) -> dict:
    if agent.store.site(site_id) is None:
        raise HTTPException(404, "site not found")
    return agent.check_site(site_id)


@app.get("/sites/{site_id}/report")
def report(site_id: int, agent: SiteWatchAgent = Depends(get_agent)) -> dict:
    if agent.store.site(site_id) is None:
        raise HTTPException(404, "site not found")
    history = agent.store.history(site_id)
    r = analyse(history)
    return {"degraded": r.degraded, "findings": [f.__dict__ for f in r.findings],
            "baseline": r.baseline, "latest": r.latest, "scans": len(history)}


@app.post("/classify")
def classify(body: ClassifyIn, agent: SiteWatchAgent = Depends(get_agent)) -> dict:
    label, conf = agent.index.classify(body.text)
    return {"category": label, "confidence": conf,
            "neighbours": [m.__dict__ for m in agent.index.search(body.text, 3)]}
