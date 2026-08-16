# Validation Record

## Bundle-level checks

The archive is designed so that syntax and unit-level checks can run without
model weights. The following commands are the bundle contract:

```bash
bash -n scripts/*.sh
python -m compileall -q workbench tools scripts
python -m pytest -q
node --check workbench/static/app.js
```

`make validate` runs the equivalent checks in `.venv-app` after bootstrap.
Unit tests cover path confinement, ACE response/result parsing, fixed pymss argv,
stem filename discovery, the exact four-stem config contract (including the
model's inline YAML instrument list), SQLite restart behavior, and the DAW
export file contract.

## Archive build validation

The bundle itself was validated on 2026-08-17 without model weights:

```text
bash -n scripts/*.sh                         PASS
python -m compileall -q workbench tools scripts  PASS
python -m pytest -q                          22 passed
node --check workbench/static/app.js         PASS
FastAPI TestClient root/bootstrap/project contract  PASS
Makefile parse                               PASS
```

These checks verify the orchestration code and file contracts, not Metal/MLX
inference quality or runtime speed.

## Checks that require the target M4 Max

These are intentionally not marked complete until they run on the actual Mac:

```bash
make bootstrap
make models
make doctor
make start
make smoke
make smoke-generate
```

Then verify through the browser:

1. text-only draft generation;
2. reference-audio generation;
3. XL SFT quality generation;
4. `MelBandRoformer4StemFTLarge.ckpt` separation through MLX;
5. playback of drums, bass, other, and vocals;
6. DAW export and simultaneous import at time zero;
7. Finder reveal and ACE Studio launch;
8. stop/start persistence.

## Why model inference is not faked

A Linux validation container cannot prove macOS MLX kernel compatibility,
Apple unified-memory behavior, Metal stability, audio-driver interaction, or
ACE Studio handoff. Codex must report those as unexecuted until it measures them
on the M4 Max. A successful import or mocked subprocess is not an inference
success.
