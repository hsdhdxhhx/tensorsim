"""FastAPI backend serving TensorSim REST API and Interactive Analytics Dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tensorsim import __version__
from tensorsim.config import SimulationConfig
from tensorsim.report import generate_markdown_report
from tensorsim.simulator import (
    SimulationRunner,
    compare_defenses,
    list_preset_scenarios,
    sweep_parameter,
)

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="TensorSim API",
    description="Bittensor Subnet Incentive Simulator, Adversarial Stress-Testing & Consensus Analytics API",
    version=__version__,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class SweepRequest(BaseModel):
    config: SimulationConfig
    param: str = Field(default="kappa", description="SubnetConfig parameter to sweep")
    values: list[float] = Field(default_factory=lambda: [0.3, 0.4, 0.5, 0.6, 0.7])


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Dashboard assets not found.")
    return FileResponse(str(index_file))


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    return {"status": "ok", "service": "tensorsim", "version": __version__}


@app.get("/api/scenarios")
def api_scenarios() -> dict[str, Any]:
    return {"scenarios": list_preset_scenarios()}


@app.post("/api/simulate")
def api_simulate(config: SimulationConfig) -> dict[str, Any]:
    return SimulationRunner(config).run()


@app.post("/api/compare")
def api_compare(config: SimulationConfig) -> dict[str, Any]:
    return compare_defenses(config)


@app.post("/api/sweep")
def api_sweep(req: SweepRequest) -> dict[str, Any]:
    try:
        rows = sweep_parameter(req.config, req.param, req.values)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"param": req.param, "results": rows}


@app.post("/api/report/markdown", response_class=PlainTextResponse)
def api_report_markdown(config: SimulationConfig) -> PlainTextResponse:
    sim_out = SimulationRunner(config).run()
    md = generate_markdown_report(sim_out)
    return PlainTextResponse(
        content=md,
        headers={
            "Content-Disposition": f'attachment; filename="tensorsim-audit-{config.attack.scenario_name}.md"'
        },
    )
