# Graphify Outputs

This directory is the local output location for the generated Graphify
knowledge graph. The generated `graph.json`, `graph.html`, `GRAPH_REPORT.md`,
and other runtime artefacts are excluded from version control. Only this usage
document is tracked; all other contents of `docs/graphify/` remain local.

Generated visualizations can contain local query history, session metadata,
or absolute filesystem paths and must not be committed.

Invoke the global Codex skill as `$graphify .` from the repository root. The
repository instructions redirect Graphify's default `graphify-out/` location
to this directory. For direct CLI commands, set the output override explicitly:

```bash
GRAPHIFY_OUT=docs/graphify \
GRAPHIFY_QUERY_LOG_DISABLE=1 \
UV_CACHE_DIR=/tmp/graphify-uv-cache \
NUMBA_CACHE_DIR=/tmp/graphify-numba-cache \
MPLCONFIGDIR=/tmp/graphify-matplotlib \
graphify query "<question>"
```

Do not edit generated Graphify artefacts manually. Rebuild or update them with
the Graphify skill instead. Local research data under `data/` and generated
model artefacts under `outputs/` are excluded from the graph corpus.

## Platform-specific Python interpreters

Graphify's `.graphify_python` runtime marker accepts exactly one executable
path. This local graph therefore keeps one candidate per platform:

- `.graphify_python.windows` for native Windows
- `.graphify_python.linux` for Linux or WSL

Before a workflow calls Graphify's Python modules directly, select the marker
for the current platform. On native Windows PowerShell:

```powershell
Copy-Item docs\graphify\.graphify_python.windows docs\graphify\.graphify_python
```

On Linux or WSL:

```bash
cp docs/graphify/.graphify_python.linux docs/graphify/.graphify_python
```

The platform marker files are local runtime configuration and remain excluded
from version control. A `.graphify_python` value from the other operating
system is a stale selection, not a requirement to use that operating system.
