"""The AI assistant's guardrails (Plan §53.6), enumerated and enforced
server-side — the list before the model.

CAN: propose source edits (a diff the author must click to apply),
explain a script's behavior (the version pinned), and convert between
dialects (the converter's interactive mode). CANNOT: deploy anything
(there is no API path from the assistant to the deploy form), trade
anything (no order shapes exist in this surface — a request that names
orders is refused with the boundary stated), edit another user's
library (grants are per-user), publish to the marketplace (publication
is the author's action), or approve its own suggestions (the apply
button is the author's, and the author's attribution lands on the
version the suggestion becomes).

The quality loop (§53.6): an accepted suggestion applies through the
same save-a-version motion as human code, with provenance recording that
it was accepted — feeding the assistant's own metrics — and the
validation gate (the round trip, the golden fixtures) treats it exactly
like bad human code if it breaks behavior."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..engines.library import save_version
from ..models.library import Script, ScriptVersion

# §53.6, the enumeration. The boundary list the API answers WITH, so the
# refusal is a stated rule, not a silent no.
CAN_DO = ("propose edits (applied only on the author's click)",
          "explain a script's behavior (version pinned)",
          "convert between dialects (the converter's interactive mode)")
CANNOT_DO = ("deploy anything (no API path to the deploy form)",
             "trade anything (no order shapes in this surface)",
             "edit another user's library (grants are per-user)",
             "publish to the marketplace (the author's action)",
             "approve its own suggestions (the apply button is the author's)")

ORDER_INTENT = ("order", "trade", "buy", "sell", "position", "deploy",
                "publish", "marketplace", "relay", "ticket")


def _refuses_trading_authority(action: str, payload: dict[str, Any]) -> str | None:
    """§53.6: the surface has no order shapes — a request that names
    trading authority is refused WITH the boundary, not just an error."""
    blob = " ".join([action, str(payload.get("note", "")),
                     str(payload.get("target", ""))]).lower()
    hit = [word for word in ORDER_INTENT if word in blob.split()]
    return (f"refused: the assistant has no trading authority — '{hit[0]}' is "
            "outside a surface whose power ends at suggesting code (§53.6). "
            "What should become an order goes through a human's confirm or a "
            "strategy's signal path.") if hit else None


def assist(db: Session, user_id: int, action: str,
           payload: dict[str, Any]) -> dict[str, Any]:
    """The assistant's entire surface. Deterministic in this build: the
    suggestion machinery is the builder's own parameter transforms, so
    every suggestion is reproducible and its acceptance is the author's
    click — never the assistant's."""
    refusal = _refuses_trading_authority(action, payload)
    if refusal:
        return {"ok": False, "refusal": refusal, "can_do": CAN_DO,
                "cannot_do": CANNOT_DO}

    version = db.get(ScriptVersion, int(payload.get("version_id", 0)))
    if version is None:
        return {"ok": False, "refusal": "unknown version — the assistant "
                "explains and edits pinned versions only"}
    script = db.get(Script, version.script_id)
    if script is None or script.owner_id != user_id:
        return {"ok": False, "refusal": "cannot edit another user's library "
                "(grants are per-user, §53.6)"}

    if action == "explain":
        # §53.6: the boundary list ships with EVERY response — the AI
        # surface's safety is a list before it is a model
        return {"ok": True, "action": "explain",
                "version": {"id": version.id, "version_no": version.version_no},
                "explanation": _explain(version),
                "provenance": version.provenance,
                "can_do": CAN_DO, "cannot_do": CANNOT_DO}

    if action == "propose_edit":
        proposal = _propose(version, payload)
        return {"ok": True, "action": "propose_edit",
                "version": {"id": version.id, "version_no": version.version_no},
                "proposed_spec": proposal["spec"],
                "rationale": proposal["rationale"],
                "can_do": CAN_DO, "cannot_do": CANNOT_DO,
                "note": "a suggestion, not an edit — it enters the library "
                        "only through the author's apply click (save a version)"}

    if action == "convert":
        from ..engines.library import convert as do_convert

        target = payload.get("target", "mql5")
        try:
            new_script, new_version = do_convert(db, version, target)
        except ValueError as exc:
            return {"ok": False, "refusal": str(exc)}
        return {"ok": True, "action": "convert",
                "new_script_id": new_script.id, "new_version_id": new_version.id,
                "provenance": new_version.provenance,
                "note": "a conversion is a suggestion: the converted script "
                        "opened as a new script for the author's review (§53.2)"}

    return {"ok": False, "refusal": f"unknown action {action!r}",
            "can_do": CAN_DO, "cannot_do": CANNOT_DO}


def _explain(version: ScriptVersion) -> str:
    spec = version.spec or {}
    if not spec:
        return (f"version {version.version_no}: Pine source, "
                f"{len(version.source.splitlines())} lines")
    parts = [f"version {version.version_no}: a {spec.get('kind', 'strategy')} "
             f"strategy spec"]
    for key in ("fast", "slow", "qty"):
        if key in spec:
            parts.append(f"{key}={spec[key]}")
    return ", ".join(parts)


def _propose(version: ScriptVersion, payload: dict[str, Any]) -> dict[str, Any]:
    """A deterministic suggestion: adjust one spec parameter. The
    assistant proposes; the author applies (§53.6)."""
    spec = dict(version.spec or {})
    if not spec:
        return {"spec": spec,
                "rationale": "the version is raw Pine — the assistant's "
                             "parameter suggestions apply to spec-backed versions"}
    key = payload.get("parameter", "fast")
    if key not in spec:
        available = [k for k in ("fast", "slow", "qty") if k in spec]
        return {"spec": spec,
                "rationale": f"parameter {key!r} is not tunable; tunables: {available}"}
    direction = payload.get("direction", "up")
    value = float(spec[key])
    spec[key] = round(value * (1.1 if direction == "up" else 0.9), 6)
    return {"spec": spec,
            "rationale": f"{key} {direction}: {value} -> {spec[key]} — a "
                         "suggestion to validate against the golden fixtures "
                         "before applying; the apply click is the author's"}


def apply_suggestion(db: Session, script: Script, author_id: int,
                     base_version: ScriptVersion, proposed_spec: dict[str, Any],
                     rationale: str) -> ScriptVersion:
    """The author's APPLY click: the suggestion becomes a version with
    assistant attribution (§53.4: the graph records that a suggestion
    was accepted, feeding the assistant's quality metrics) — through the
    same save-a-version motion as human code, validated the same way."""
    from ..engines.strategy_builder import emit_pine

    return save_version(
        db, script, author_id,
        source=emit_pine(proposed_spec), spec=proposed_spec,
        message="feat: apply assistant suggestion",
        provenance={"assistant": True, "suggestion": rationale})
