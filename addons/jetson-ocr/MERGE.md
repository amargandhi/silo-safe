# Merge notes

The add-on is intentionally isolated so ongoing SiloSafe work can continue.

## New files

- `apps/agent/silo_safe_agent/edge_intake.py`
- `apps/agent/tests/test_edge_intake.py`
- `apps/agent/scripts/prepare_edge_run.py`
- `addons/jetson-ocr/*`

These can be copied without touching the existing fixture, extraction, gate,
or CaseReport contract modules.

## Existing-file integration surface

`apps/agent/silo_safe_agent/agent_app.py` has only three edge hooks:

1. import the edge-intake helpers and declare two separate state keys;
2. evaluate `agent.edge-receipt` before loading either protocol fixture only
   when the main request includes `--edge-silo`;
3. after the ordinary CaseReport is stored, log a non-applied case link.

`apps/agent/pyproject.toml` adds one optional config default:

```toml
edge-receipt = ""
```

The remaining edits are documentation only. If `agent_app.py` changes during
parallel development, reapply the three hooks around the current orchestration;
do not copy an older whole-file version over newer SiloSafe work.
