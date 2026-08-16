# Operations Guide

## 1. First setup

Run from this repository root.

```bash
cp .env.example .env
make bootstrap
make models
make doctor
make start
```

`make bootstrap` creates three isolated environments. `make models` can consume
tens of gigabytes and may run for a long time. Interrupted Hugging Face downloads
can normally be resumed by running the same command again.

Open:

```text
http://127.0.0.1:8787
```

Stop cleanly:

```bash
make stop
```

## 2. Codex execution order

For a lightweight Codex model, do not ask for an undifferentiated “set up
everything and fix whatever happens” task. Use the phase prompts from
`CODEX_PROMPT.md`.

Recommended sequence:

```text
Phase 0: machine and repository inspection
Phase 1: environments
Phase 2: models and registration
Phase 3: static verification
Phase 4: service startup
Phase 5: 10-second generation
Phase 6: reference generation
Phase 7: stem separation
Phase 8: DAW export
Phase 9: ACE Studio handoff
Phase 10: restart/queue durability
Phase 11: measured M4 Max tuning
```

Stop at the first failed phase. Preserve the actual error and log before editing.

## 3. Reuse the existing pymss checkpoint

Locate likely copies without scanning the entire home directory:

```bash
make find-pymss-model
./scripts/find_pymss_model.sh /Volumes/AudioModels ~/Downloads
```

When both exact files already exist:

```bash
./scripts/setup_pymss_model.sh \
  /absolute/path/to/MelBandRoformer4StemFTLarge.ckpt \
  /absolute/path/to/config.yaml
```

When only the exact checkpoint exists:

```bash
./scripts/setup_pymss_model.sh \
  /absolute/path/to/MelBandRoformer4StemFTLarge.ckpt
```

The script retrieves only the pinned `config.yaml` if needed, validates
`num_stems: 4` and the four expected instrument names, then registers the model
in the Workbench-specific registry. External assets are linked into the
Workbench model directory instead of copied. The script does not delete the
user's existing pymss model directory or global registry.

Verify:

```bash
PYMSS_USER_MODELS="$PWD/data/pymss/user_models.json" \
  .venv-pymss/bin/pymss list --user-only
```

The alias must be:

```text
melband_4stem_ft_large
```

## 4. Daily workflow

### Start

```bash
make start
```

The launcher starts ACE-Step first, waits for health, then starts Workbench and
opens the browser.

### Create and iterate

1. Create a project.
2. Optionally upload a reference.
3. Enter prompt and lyrics.
4. Use `Draft / XL Turbo` for exploration.
5. Audition the returned takes.
6. Mark useful takes with Star or Keep.
7. Use “条件をフォームへ” to reuse the exact conditions.
8. Disable Random seed when repeating a known seed.
9. Select `Quality / XL SFT` for the final local generation pass.

### Separate

Press “4-stem分離” only for promising candidates. Workbench invokes the exact
registered model and queues the work behind any active ACE-Step job.

### Export

After four stem players appear, press “DAW書き出し”. Press “Outputを表示” to
open the completed folder in Finder.

### Hand off

- DAW: import `01_` through `04_` together at time zero.
- ACE Studio: drag only the stems needed for vocal/instrument work.
- Keep `00_mix_original.wav` as the untouched generation reference.

## 5. Status and logs

```bash
make status
make logs
```

Files:

```text
logs/acestep-api.log
logs/workbench.log
data/logs/jobs/<job-id>.log
```

The UI job message is deliberately short. The per-job log is the source for
subprocess command, upstream task ID, stdout/stderr, and traceback.

### Log rotation

`logs/acestep-api.log` and `logs/workbench.log` are append-only for the life
of a running service (`start_all.sh` redirects with `>>`) and are not rotated
automatically while the services are up. `data/logs/jobs/<job-id>.log` files
accumulate one per job and are never deleted automatically either, since they
are the durable record of what a job actually did.

This is a deliberate choice, not an oversight: a single-user localhost
workbench does not need a log daemon, and truncating a log out from under a
running process can produce misleading line numbers in `tail -f`.

To bound growth:

```bash
make stop
make clean-runtime   # removes .run/ PIDs and logs/*.log only
make start
```

`clean-runtime` never touches `data/logs/jobs/`, `data/`, or `output/`.
Prune old per-job logs manually if disk space matters, e.g.:

```bash
find data/logs/jobs -name '*.log' -mtime +30 -delete
```

If unattended long-term operation is needed, use `newsyslog`/`logrotate`-style
external rotation on `logs/*.log` instead of adding a rotation dependency to
the Workbench itself.

## 6. Tests

Static and unit tests:

```bash
make validate
make lint
```

HTTP health and model-list smoke test:

```bash
make smoke
```

Actual 10-second generation:

```bash
make smoke-generate
```

The actual-generation smoke test creates a project named `smoke-<timestamp>`.
It does not separate or export automatically.

## 7. Backups

Back up these:

```text
data/workbench.sqlite3
data/projects/
output/
.env
data/environment/
```

Do not back up model caches unless network download time matters:

```text
models/
vendor/ACE-Step-1.5/.venv/
.venv-app/
.venv-pymss/
```

For a consistent DB backup while the app is running:

```bash
sqlite3 data/workbench.sqlite3 \
  ".backup 'data/workbench-backup.sqlite3'"
```

A simpler safe method is `make stop`, copy `data/`, then `make start`.

## 8. Updating ACE-Step

Do not track upstream `main` during production work.

1. Stop services.
2. Read release notes.
3. Change both `ACESTEP_REF` and `ACESTEP_EXPECTED_COMMIT` in `.env.example` and `.env`.
4. Create a branch/commit for the pin update.
5. Run:

```bash
make bootstrap
make doctor
make smoke
make smoke-generate
```

6. Check reference generation manually.
7. Check stem separation and export.
8. Record the new commit under `data/environment/`.

Do not run `uv sync --upgrade` in upstream unless the chosen release requires it.
The pinned upstream lock is the baseline.

## 9. Updating pymss

The baseline is exactly `pymss==2.1.3`. Workbench uses the custom-model registry
commands introduced in the 2.1 line, so downgrading to 2.0.14 breaks setup unless
the adapter is redesigned. Any update can affect CLI output names, registry
format, MLX fallback behavior, and dependency versions. Change `PYMSS_VERSION`
deliberately, then recreate only `.venv-pymss`:

```bash
rm -rf .venv-pymss
uv venv --python 3.12 .venv-pymss
uv pip install --python .venv-pymss/bin/python \
  --upgrade "pymss==${PYMSS_VERSION:-2.1.3}" "huggingface_hub>=0.34,<2"
./scripts/setup_pymss_model.sh \
  /path/to/MelBandRoformer4StemFTLarge.ckpt \
  /path/to/config.yaml
make test
```

Then run one known reference song through separation and compare it by ear before
adopting the update.

## 10. Clean-up

Remove only transient PID and service log files:

```bash
make clean-runtime
```

Remove all completed exports only after an interactive confirmation:

```bash
make clean-output
```

There is intentionally no command that automatically deletes generated
candidates or model weights.
