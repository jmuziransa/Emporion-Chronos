"""The script library (Plan §53.4, §36.8, §53.3) — versions as nodes,
edges as first-class rows, notebooks as saved research.

The plan's rule, taken literally: every script's history is a GRAPH, not
a list — edit, conversion, fork, and merge edges are rows, not strings
in a changelog, because the structure is the feature: "cheap to store
correctly from day one and impossible to reconstruct later". A version
carries its author, timestamp, and a conventional-commit message (feat /
fix / tune) so a tune is distinguishable from a behavior change."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, Text)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from .identity import utcnow


class Script(Base):
    """A script in a user's library: Pine source or a builder spec."""

    __tablename__ = "scripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(8), default="pine")   # pine | spec | mql5
    current_version_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ScriptVersion(Base):
    """§53.1: every save is a version — source, spec, changelog line,
    provenance (builder blocks, a converter, or an accepted assistant
    suggestion, which feeds the assistant's own quality metrics)."""

    __tablename__ = "script_versions"
    __table_args__ = (Index("ix_scriptversions_script", "script_id", "version_no"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("scripts.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    source: Mapped[str] = mapped_column(Text, default="")
    spec: Mapped[dict] = mapped_column(JSON, default=dict)
    message: Mapped[str] = mapped_column(String(200), default="")
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ScriptEdge(Base):
    """§53.4's edges, first-class: edit (N+1 from N), conversion (through
    a converter), fork (into another library), merge (from the diff
    tool — rare, advanced, explicit)."""

    __tablename__ = "script_edges"
    __table_args__ = (Index("ix_scriptedges_to", "to_version_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))     # edit | conversion | fork | merge
    from_version_id: Mapped[int | None] = mapped_column(Integer, index=True)
    to_version_id: Mapped[int] = mapped_column(Integer, index=True)
    note: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notebook(Base):
    """§53.3: research without a new engine — SQL cells against DuckDB
    over the Parquet archive, outputs saved with the notebook. A
    notebook can compute anything; anything that should become an order
    goes through a human's confirm or a strategy's signal path."""

    __tablename__ = "notebooks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    cells: Mapped[list] = mapped_column(JSON, default=list)   # [{kind: "sql", body}]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotebookRun(Base):
    """One execution: the outputs, the metered costs, and whether the
    budget held. Runs never mutate the record — outputs save with the
    notebook (§53.5's boundary)."""

    __tablename__ = "notebook_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    notebook_id: Mapped[int] = mapped_column(ForeignKey("notebooks.id"), index=True)
    outputs: Mapped[list] = mapped_column(JSON, default=list)
    queries: Mapped[int] = mapped_column(Integer, default=0)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    over_budget: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
