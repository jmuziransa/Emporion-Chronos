"""The library API (Plan §53) — scripts, the version graph, the AI
assistant's guarded surface, and the notebook kernel over HTTP.

The editor's loop (§53.1): write, attach, test, iterate — every save a
version, every version an edge. The assistant participates without a
new path (§53.6): suggestions apply through the same save-a-version
motion. The notebooks (§53.3) run read-only, budget-metered SQL against
the Parquet archive; what they compute that should become an order goes
through a human's confirm, never a direct relay call."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..engines.assistant import CAN_DO, CANNOT_DO, apply_suggestion, assist
from ..engines.library import (diff_versions, fork, graph, rollback,
                               save_version)
from ..engines.notebooks import QUERY_BUDGET, SECONDS_BUDGET, run_notebook
from ..models.identity import User
from ..models.library import Notebook, Script, ScriptVersion
from .deps import get_current_user

router = APIRouter(prefix="/api/library", tags=["library"])


def _own_script(db: Session, user: User, script_id: int) -> Script:
    script = db.get(Script, script_id)
    if script is None or script.owner_id != user.id:
        raise HTTPException(404, "script not found")
    return script


def _version(db: Session, script: Script, version_id: int) -> ScriptVersion:
    version = db.get(ScriptVersion, version_id)
    if version is None or version.script_id != script.id:
        raise HTTPException(404, "version not found on this script")
    return version


# -- scripts + versions (§53.1, §53.4) --------------------------------------------

class ScriptCreate(BaseModel):
    name: str
    kind: str = "pine"          # pine | spec
    source: str = ""
    spec: dict = {}
    message: str = "feat: initial version"
    provenance: dict = {}


class VersionSave(BaseModel):
    source: str = ""
    spec: dict = {}
    message: str
    provenance: dict = {}


@router.post("/scripts", status_code=201)
def create_script(body: ScriptCreate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    if body.kind not in ("pine", "spec", "mql5"):
        raise HTTPException(422, "kind must be pine, spec, or mql5")
    script = Script(owner_id=user.id, name=body.name, kind=body.kind)
    db.add(script)
    db.flush()
    try:
        version = save_version(db, script, user.id, source=body.source,
                               spec=body.spec, message=body.message,
                               provenance=body.provenance,
                               edge_kind="edit", edge_from_id=None)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"script_id": script.id, "version_id": version.id,
            "version_no": version.version_no}


@router.get("/scripts")
def list_scripts(user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Script).where(
        Script.owner_id == user.id).order_by(Script.id.desc())).all()
    out = []
    for s in rows:
        current = db.get(ScriptVersion, s.current_version_id)
        out.append({"id": s.id, "name": s.name, "kind": s.kind,
                    "current_version_no": current.version_no if current else None,
                    "current_message": current.message if current else None,
                    "updated_at": current.created_at.isoformat() if current else None})
    return out


@router.post("/scripts/{script_id}/versions", status_code=201)
def save(body: VersionSave, script_id: int, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    """The one door: a save is a version with a conventional message,
    linked by an edit edge to what it replaces (§53.1, §36.8)."""
    script = _own_script(db, user, script_id)
    try:
        version = save_version(db, script, user.id, source=body.source,
                              spec=body.spec, message=body.message,
                              provenance=body.provenance)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"version_id": version.id, "version_no": version.version_no}


@router.get("/scripts/{script_id}/versions/{version_id}/diff/{other_id}")
def diff(script_id: int, version_id: int, other_id: int,
         user: User = Depends(get_current_user),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    """Any two versions, not just adjacent ones; comment-only changes
    marked as such (§36.8)."""
    script = _own_script(db, user, script_id)
    return diff_versions(_version(db, script, version_id),
                         _version(db, script, other_id))


@router.get("/scripts/{script_id}/graph")
def get_graph(script_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    return graph(db, _own_script(db, user, script_id))


class RollbackBody(BaseModel):
    to_version_id: int


@router.post("/scripts/{script_id}/rollback")
def do_rollback(script_id: int, body: RollbackBody,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    """One click to any prior version — an audited event; history is
    never rewritten, the rollback is itself a new version (§36.8)."""
    script = _own_script(db, user, script_id)
    target = _version(db, script, body.to_version_id)
    version = rollback(db, script, target, user.id)
    return {"version_id": version.id, "version_no": version.version_no,
            "note": "audited: the rollback is a new version, not a rewrite"}


class ForkBody(BaseModel):
    version_id: int
    name: str


@router.post("/forks", status_code=201)
def do_fork(body: ForkBody, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)) -> dict[str, Any]:
    """Fork a version into your library — lineage recorded (§53.4: a
    buyer deserves to know)."""
    source_version = db.get(ScriptVersion, body.version_id)
    if source_version is None:
        raise HTTPException(404, "version not found")
    script, version = fork(db, source_version, user.id, body.name)
    return {"script_id": script.id, "version_id": version.id,
            "provenance": version.provenance}


# -- the AI assistant (§53.6) --------------------------------------------------------

class AssistantBody(BaseModel):
    action: str         # explain | propose_edit | convert
    version_id: int
    parameter: str = "fast"
    direction: str = "up"
    target: str = "mql5"
    note: str = ""


@router.post("/assistant")
def assistant(body: AssistantBody, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    """The assistant's entire surface, with its guardrails stated in
    every response (§53.6: the AI surface's safety is a list before it
    is a model)."""
    return assist(db, user.id, body.action, body.model_dump())


class ApplyBody(BaseModel):
    version_id: int
    spec: dict
    rationale: str = "assistant suggestion"


@router.post("/scripts/{script_id}/apply-suggestion", status_code=201)
def apply(script_id: int, body: ApplyBody,
          user: User = Depends(get_current_user),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    """The author's APPLY click — the only way a suggestion becomes
    code: the same save-a-version motion, with assistant attribution on
    the version (§53.4)."""
    script = _own_script(db, user, script_id)
    base = _version(db, script, body.version_id)
    version = apply_suggestion(db, script, user.id, base, body.spec,
                               body.rationale)
    return {"version_id": version.id, "version_no": version.version_no,
            "note": "the accepted suggestion is a version — the golden "
                    "fixtures treat it exactly like human code"}


# -- notebooks (§53.3, §53.5) ------------------------------------------------------------

class NotebookCreate(BaseModel):
    title: str
    cells: list[dict] = []      # [{kind: "sql", body: "SELECT ..."}]


class NotebookPatch(BaseModel):
    title: str | None = None
    cells: list[dict] | None = None


@router.post("/notebooks", status_code=201)
def create_notebook(body: NotebookCreate,
                    user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    row = Notebook(owner_id=user.id, title=body.title, cells=body.cells)
    db.add(row)
    db.commit()
    return {"id": row.id, "title": row.title,
            "budget": {"queries": QUERY_BUDGET, "seconds": SECONDS_BUDGET}}


@router.get("/notebooks")
def list_notebooks(user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Notebook).where(
        Notebook.owner_id == user.id).order_by(Notebook.id.desc())).all()
    return [{"id": n.id, "title": n.title, "cells": len(n.cells or []),
             "updated_at": n.updated_at.isoformat() if n.updated_at else None}
            for n in rows]


@router.get("/notebooks/{notebook_id}")
def get_notebook(notebook_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    row = db.get(Notebook, notebook_id)
    if row is None or row.owner_id != user.id:
        raise HTTPException(404, "notebook not found")
    return {"id": row.id, "title": row.title, "cells": row.cells,
            "budget": {"queries": QUERY_BUDGET, "seconds": SECONDS_BUDGET}}


@router.patch("/notebooks/{notebook_id}")
def patch_notebook(notebook_id: int, body: NotebookPatch,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    row = db.get(Notebook, notebook_id)
    if row is None or row.owner_id != user.id:
        raise HTTPException(404, "notebook not found")
    if body.title is not None:
        row.title = body.title
    if body.cells is not None:
        row.cells = body.cells
    db.commit()
    return {"id": row.id, "cells": len(row.cells or [])}


@router.post("/notebooks/{notebook_id}/run")
def run(notebook_id: int, user: User = Depends(get_current_user),
        db: Session = Depends(get_db)) -> dict[str, Any]:
    """Run the kernel: read-only, budget-metered, costs visible per
    query. Outputs save with the notebook — never to the record."""
    row = db.get(Notebook, notebook_id)
    if row is None or row.owner_id != user.id:
        raise HTTPException(404, "notebook not found")
    from ..core.config import get_settings
    from ..data import ParquetArchive

    archive = ParquetArchive(getattr(get_settings(), "archive_root", "data"))
    run = run_notebook(db, row, archive)
    return {"run_id": run.id, "queries": run.queries, "seconds": run.seconds,
            "over_budget": run.over_budget, "outputs": run.outputs}
