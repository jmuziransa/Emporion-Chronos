"""The library engine (Plan §53.1, §53.4, §36.8) — the version graph.

Nothing enters the library outside versioning: saves, builder
compositions, conversions, forks, rollbacks, and accepted assistant
suggestions are all "save a version" motions, each leaving an edge.
The diff is line-level with syntax awareness (comment-only changes are
marked as such, so a tune is distinguishable from a behavior change),
any two versions compare (not just adjacent ones), and rollback is
itself an audited event — one click to any prior version, recorded like
every other deliberate action."""

from __future__ import annotations

import difflib
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engines.relay.audit import AuditChain
from ..models.identity import utcnow
from ..models.library import Script, ScriptEdge, ScriptVersion

CONVENTIONAL = re.compile(r"^(feat|fix|tune|revert)(\([a-z0-9_-]+\))?:\s+.+",
                          re.IGNORECASE)
COMMENT_MARKERS = ("//", "#")


def validate_message(message: str) -> str | None:
    """§36.8: conventional commits for strategies — feat/fix/tune, so a
    tune is distinguishable from a behavior change. A rollback is a
    'revert' — also conventional, also honest."""
    if not CONVENTIONAL.match((message or "").strip()):
        return ("message must follow the strategy convention — "
                "feat|fix|tune|revert(scope): what changed — so a tune is "
                "distinguishable from a behavior change (§36.8)")
    return None


def save_version(db: Session, script: Script, author_id: int, *,
                 source: str, spec: dict | None = None, message: str,
                 provenance: dict | None = None,
                 edge_kind: str = "edit",
                 edge_from_id: int | None = None,
                 edge_note: str = "") -> ScriptVersion:
    """The one door into the library. Validates the message, creates the
    version, links the edge, moves the script's current pointer."""
    error = validate_message(message)
    if error:
        raise ValueError(error)
    last = db.scalars(select(ScriptVersion).where(
        ScriptVersion.script_id == script.id)
        .order_by(ScriptVersion.version_no.desc()).limit(1)).first()
    version = ScriptVersion(
        script_id=script.id, author_id=author_id,
        version_no=(last.version_no + 1) if last else 1,
        source=source, spec=spec or {}, message=message.strip(),
        provenance=provenance or {})
    db.add(version)
    db.flush()
    if script.current_version_id and edge_kind == "edit":
        edge_from_id = edge_from_id or script.current_version_id
    if edge_from_id or edge_kind != "edit":
        db.add(ScriptEdge(kind=edge_kind, from_version_id=edge_from_id,
                          to_version_id=version.id, note=edge_note))
    script.current_version_id = version.id
    db.commit()
    return version


def _is_comment(line: str) -> bool:
    stripped = line.strip()
    return any(stripped.startswith(m) for m in COMMENT_MARKERS)


def diff_versions(a: ScriptVersion, b: ScriptVersion) -> dict[str, Any]:
    """§36.8's diff view: line-level, any two nodes, and syntax-aware
    enough to mark a comment-only change as such."""
    lines_a, lines_b = a.source.splitlines(), b.source.splitlines()
    unified = list(difflib.unified_diff(
        lines_a, lines_b, fromfile=f"v{a.version_no}", tofile=f"v{b.version_no}",
        lineterm=""))
    # comment-only: the CODE is identical; only comments changed (added,
    # removed, or edited) — a tune, not a behavior change (§36.8)
    code_a = [line for line in lines_a if not _is_comment(line)]
    code_b = [line for line in lines_b if not _is_comment(line)]
    comment_only = lines_a != lines_b and code_a == code_b
    return {"from_version": a.version_no, "to_version": b.version_no,
            "unified": unified,
            "comment_only": comment_only,
            "comment_only_note": ("only comments changed — a tune, not a "
                                  "behavior change (§36.8)") if comment_only else None}


def fork(db: Session, version: ScriptVersion, new_owner_id: int,
         name: str) -> tuple[Script, ScriptVersion]:
    """§53.4: a fork creates a version in the forker's library with the
    content intact and the lineage recorded — a buyer (and the
    marketplace's provenance display) deserves to know."""
    script = Script(owner_id=new_owner_id, name=name,
                    kind=_kind_for(version))
    db.add(script)
    db.flush()
    forked = ScriptVersion(
        script_id=script.id, author_id=new_owner_id, version_no=1,
        source=version.source, spec=version.spec or {},
        message=f"feat: forked from script {version.script_id} v{version.version_no}",
        provenance={"forked_from": {"script_id": version.script_id,
                                    "version_id": version.id,
                                    "version_no": version.version_no}})
    db.add(forked)
    db.flush()
    db.add(ScriptEdge(kind="fork", from_version_id=version.id,
                      to_version_id=forked.id,
                      note=f"forked into {new_owner_id}'s library"))
    script.current_version_id = forked.id
    db.commit()
    return script, forked


def _kind_for(version: ScriptVersion) -> str:
    return "spec" if (version.spec or {}).get("kind") else "pine"


def convert(db: Session, version: ScriptVersion, target: str, *,
            converter_version: str = "builder-v1") -> tuple[Script, ScriptVersion]:
    """§53.2's discipline, in code: a conversion is a SUGGESTION, not a
    fact — the converted script opens as a new script with its source
    provenance recorded, and the round trip is CHECKED where both
    dialects can run: parse(emit(spec)) must reproduce the spec exactly,
    and the check's result rides the provenance (a converter that
    silently changes semantics is worse than no converter)."""
    from ..engines.strategy_builder import emit_mql5, emit_pine, parse_spec

    if target not in ("mql5", "pine"):
        raise ValueError("target dialect must be mql5 or pine")
    spec = (version.spec or {}) or parse_spec(version.source)
    if not spec or not spec.get("kind"):
        raise ValueError("the version has no parseable spec to convert")

    round_trip_ok = None
    emitted = emit_pine(spec) if target == "pine" else emit_mql5(spec)
    if target == "pine":
        # the round trip the builder already guarantees (§36.5): parse
        # the emission back and compare
        round_trip_ok = parse_spec(emitted) == spec

    script = Script(owner_id=_owner_of(db, version), name=f"{_script_name(db, version)}→{target}",
                    kind=target)
    db.add(script)
    db.flush()
    converted = ScriptVersion(
        script_id=script.id, author_id=_owner_of(db, version), version_no=1,
        source=emitted, spec=spec,
        message=f"feat: converted from script {version.script_id} "
                f"v{version.version_no} to {target}",
        provenance={"converted_from": {"script_id": version.script_id,
                                       "version_id": version.id,
                                       "version_no": version.version_no},
                    "converter_version": converter_version,
                    "round_trip_ok": round_trip_ok})
    db.add(converted)
    db.flush()
    db.add(ScriptEdge(kind="conversion", from_version_id=version.id,
                      to_version_id=converted.id,
                      note=f"converted to {target} ({converter_version})"))
    script.current_version_id = converted.id
    db.commit()
    return script, converted


def _owner_of(db: Session, version: ScriptVersion) -> int:
    return db.get(Script, version.script_id).owner_id


def _script_name(db: Session, version: ScriptVersion) -> str:
    return db.get(Script, version.script_id).name


def rollback(db: Session, script: Script, to_version: ScriptVersion,
             author_id: int) -> ScriptVersion:
    """§36.8: one click to any prior version — which is itself an
    audited event. The rollback CREATES a new version with the old
    content (history is never rewritten), conventionally messaged."""
    AuditChain(db).append("rollback", {
        "script_id": script.id, "to_version": to_version.version_no,
        "author_id": author_id})
    return save_version(
        db, script, author_id, source=to_version.source,
        spec=to_version.spec or {},
        message=f"revert: to version {to_version.version_no}",
        provenance={"rollback_to": to_version.version_no},
        edge_note=f"rollback to v{to_version.version_no}")


def graph(db: Session, script: Script) -> dict[str, Any]:
    """The version graph as nodes and edges (§53.4): the structure is
    the feature — the diff view, the converter's round-trip checks, the
    marketplace's provenance, and the assistant's attribution all read
    from here."""
    versions = db.scalars(select(ScriptVersion).where(
        ScriptVersion.script_id == script.id).order_by(ScriptVersion.version_no)).all()
    version_ids = [v.id for v in versions]
    edges = db.scalars(select(ScriptEdge).where(
        ScriptEdge.to_version_id.in_(version_ids or [0]))).all() if version_ids else []
    return {
        "script": {"id": script.id, "name": script.name, "kind": script.kind,
                   "current_version_id": script.current_version_id},
        "nodes": [{"id": v.id, "version_no": v.version_no, "message": v.message,
                   "author_id": v.author_id, "provenance": v.provenance,
                   "created_at": v.created_at.isoformat()} for v in versions],
        "edges": [{"kind": e.kind, "from": e.from_version_id, "to": e.to_version_id,
                   "note": e.note} for e in edges],
    }
