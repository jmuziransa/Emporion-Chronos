"""Third-party repo / library integrations (v3 "universal platform" adapters).

One registry (``registry.py``) + per-repo modules:

* functional modules degrade gracefully when the tool is not installed
  (``available()`` checks + lazy imports + ``AdapterUnavailable`` errors);
* notes modules are structured documentation (``SPEC`` dicts) consumed by the
  registry — plans, install hints and effort estimates sourced from the
  reference integration matrix;
* ``mcp_catalog.py`` lists MCP servers (ours + peers).

The API exposes all of it under ``/api/v1/integrations``.
"""
from __future__ import annotations


class AdapterUnavailable(Exception):
    """Raised by functional adapters when their dependency is missing.

    The message always carries an install hint, e.g.
    ``pip install vectorbt``.
    """


__all__ = ["AdapterUnavailable"]
