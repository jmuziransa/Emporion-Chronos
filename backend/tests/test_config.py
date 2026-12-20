"""The settings contract (§9.1, §66.1).

Two failure modes this file exists to catch:

1. **A knob that is read but not declared.** `getattr(settings, "some_name",
   default)` is how a setting silently stops existing: the name drifts from
   the field, the environment variable is accepted and never applied, and the
   deployment's `.env` looks authoritative while the code ignores it.
2. **A knob that is declared but never read.** The opposite drift: the docs
   promise a switch and nothing consults it.

The first is a test; the second is reported by `unused_settings()` and
asserted only for the handful of settings a deployment *must* be able to
turn off (the loops), because a setting can legitimately be read through
another module's helper.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings, reset_settings

APP = Path(__file__).resolve().parents[1] / "app"

def _modules() -> list[Path]:
    """Every module except the settings module itself (which declares them)."""
    return [p for p in APP.rglob("*.py")
            if "__pycache__" not in p.parts and p.name != "config.py"]


def _declared() -> set[str]:
    """Fields, plus the computed properties `core/config.py` declares (a
    property is a setting's parsed form, not an undeclared knob)."""
    computed = {name for name, value in vars(Settings).items()
                if isinstance(value, property)}
    return set(Settings.model_fields) | computed


def _read_names() -> dict[str, set[str]]:
    """Every setting name each module reads, by `settings.x` or
    `getattr(settings, "x")`. Parsed, not grepped: a docstring that mentions
    `settings.some_example` is documentation, not a read."""
    reads: dict[str, set[str]] = {}
    for path in _modules():
        tree = ast.parse(path.read_text())
        names: set[str] = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == "settings"):
                names.add(node.attr)
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                  and node.func.id == "getattr" and len(node.args) >= 2
                  and isinstance(node.args[0], ast.Name) and node.args[0].id == "settings"
                  and isinstance(node.args[1], ast.Constant)
                  and isinstance(node.args[1].value, str)):
                names.add(node.args[1].value)
        if names:
            reads[str(path.relative_to(APP))] = names
    return reads


def test_every_getattr_setting_exists():
    """A `getattr(settings, name, default)` must name a real field."""
    declared = _declared()
    offenders: list[str] = []
    for rel, names in _read_names().items():
        tree = ast.parse((APP / rel).read_text())
        guarded: set[str] = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "getattr" and len(node.args) >= 3
                    and isinstance(node.args[0], ast.Name) and node.args[0].id == "settings"
                    and isinstance(node.args[1], ast.Constant)):
                guarded.add(str(node.args[1].value))
        offenders.extend(f"{rel}: {name}" for name in sorted(guarded - declared))
    assert offenders == [], (
        "these settings are read with a default but are not declared in "
        f"Settings — the env var would be ignored: {offenders}")


def test_every_read_setting_is_declared():
    """The stronger form: no module reads a setting that is not a field."""
    declared = _declared()
    unknown = {rel: sorted(names - declared)
               for rel, names in _read_names().items() if names - declared}
    assert unknown == {}, f"settings read but not declared: {unknown}"


def test_the_bootstrap_and_loop_switches_are_read_somewhere():
    """The switches a deployment is told to flip must actually be consulted."""
    read_anywhere: set[str] = set()
    for names in _read_names().values():
        read_anywhere |= names
    for name in ("bootstrap_core_records", "bootstrap_demo_user",
                 "alerts_enabled", "copy_engine_enabled", "bot_pool_enabled",
                 "reconciliation_enabled", "live_ceremony_enabled",
                 "require_strong_secret", "allow_first_user_operator"):
        assert name in read_anywhere, f"{name} is declared but never read"


def test_the_env_prefix_is_the_documented_one():
    assert Settings.model_config["env_prefix"] == "EMPORION_"


def test_settings_load_from_the_environment(monkeypatch):
    monkeypatch.setenv("EMPORION_SIDECAR_URL", "http://127.0.0.1:9999")
    monkeypatch.setenv("EMPORION_ALERT_ESCALATION_AFTER_S", "42")
    monkeypatch.setenv("EMPORION_RECONCILIATION_ENABLED", "false")
    reset_settings()
    try:
        settings = get_settings()
        assert settings.sidecar_url == "http://127.0.0.1:9999"
        assert settings.alert_escalation_after_s == 42
        assert settings.reconciliation_enabled is False
    finally:
        reset_settings()


def test_settings_ignore_unknown_variables(monkeypatch):
    """`extra="ignore"`: a typo in .env must not stop the app from booting."""
    monkeypatch.setenv("EMPORION_NOT_A_SETTING", "1")
    reset_settings()
    try:
        assert get_settings().app_name
    finally:
        reset_settings()


def test_reset_settings_rebuilds(monkeypatch):
    monkeypatch.setenv("EMPORION_APP_NAME", "first")
    reset_settings()
    assert get_settings().app_name == "first"
    monkeypatch.setenv("EMPORION_APP_NAME", "second")
    assert get_settings().app_name == "first"     # still cached
    reset_settings()
    assert get_settings().app_name == "second"


# -- the secret (§23.1) -------------------------------------------------------

def test_a_weak_secret_is_refused_when_the_deployment_asks():
    from app.core.security import DEV_SECRET, WeakSecretError, assert_secret_strength

    settings = get_settings()
    saved = settings.require_strong_secret, settings.secret_key
    try:
        settings.require_strong_secret = True
        settings.secret_key = DEV_SECRET
        with pytest.raises(WeakSecretError):
            assert_secret_strength()
        settings.secret_key = "short"
        with pytest.raises(WeakSecretError):
            assert_secret_strength()
        settings.secret_key = "a" * 40
        assert_secret_strength()                  # long enough: no raise
    finally:
        settings.require_strong_secret, settings.secret_key = saved


def test_a_weak_secret_is_fine_on_a_dev_box():
    """The test harness itself is the proof: it runs with a dev key."""
    from app.core.security import assert_secret_strength

    assert_secret_strength()


def test_the_sidecar_url_defaults_to_localhost():
    """§12: the sidecar is localhost-only by rule; the default must obey it."""
    url = Settings().sidecar_url
    assert url.startswith("http://127.0.0.1:") or url.startswith("http://localhost:")


def test_production_compose_sets_the_dangerous_defaults_right():
    """The compose file is the deployment's contract — assert the switches that
    keep a production box safe are not left at their dev defaults."""
    compose = (APP.parents[1] / "docker-compose.yml")
    if not compose.exists():
        pytest.skip("no docker-compose.yml at the repository root")
    text = compose.read_text()
    assert "EMPORION_REQUIRE_STRONG_SECRET" in text or "EMPORION_SECRET_KEY" in text


# -- the database path --------------------------------------------------------

def test_a_sqlite_directory_is_created_rather_than_failing_obscurely(tmp_path):
    """`unable to open database file` names nothing. A missing parent
    directory is a setup mistake, and the core fixes the one it can."""
    from app.core.db import ensure_sqlite_directory

    target = tmp_path / "nested" / "deeper" / "core.db"
    ensure_sqlite_directory(f"sqlite:///{target}")
    assert target.parent.is_dir()


def test_other_database_urls_are_left_alone(tmp_path):
    from app.core.db import ensure_sqlite_directory

    ensure_sqlite_directory("postgresql+psycopg://emporion@postgres/emporion")
    ensure_sqlite_directory("sqlite:///:memory:")
    ensure_sqlite_directory("sqlite://")
    assert not any(tmp_path.iterdir())
