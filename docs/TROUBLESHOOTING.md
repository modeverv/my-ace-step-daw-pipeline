# Troubleshooting

Always start with:

```bash
make status
make doctor
tail -n 200 logs/acestep-api.log
tail -n 200 logs/workbench.log
```

For one failed operation, inspect:

```text
data/logs/jobs/<job-id>.log
```

## ACE-Step never becomes healthy

Check:

```bash
cat .run/acestep-api.pid
ps -p "$(cat .run/acestep-api.pid)" -o pid,etime,rss,command
tail -n 300 logs/acestep-api.log
```

Typical causes:

- model download incomplete;
- wrong `ACESTEP_CHECKPOINTS_DIR`;
- pin and model-code mismatch;
- unavailable disk space;
- MLX/transformers wheel mismatch;
- another process already owns port 8001.

Verify the loaded model directories:

```bash
ls -lah models/acestep/
```

Do not change profiles to a smaller model merely to make the error disappear.
First confirm whether the requested XL models exist and are listed by:

```bash
curl -fsS http://127.0.0.1:8001/v1/models | python3 -m json.tool
```

## Workbench is healthy but says ACE-Step offline

```bash
curl -v http://127.0.0.1:8001/health
```

Confirm `.env`:

```text
ACESTEP_API_BASE=http://127.0.0.1:8001
```

If an API key is enabled in the ACE server, set the same key in
`ACESTEP_API_KEY`, stop, and restart both services.

## Generation job stays queued

The Workbench intentionally has one worker. Check whether another generation,
separation, or export job is running. The Jobs panel shows the order.

If no job is running but the queue appears stale:

```bash
make stop
make start
```

Queued/running rows from the interrupted process will become failed. Resubmit
only the intended job.

## Generation fails after `/release_task`

Find the ACE task ID in the job log and query it manually:

```bash
curl -fsS -X POST http://127.0.0.1:8001/query_result \
  -H 'Content-Type: application/json' \
  -d '{"task_id_list":["TASK_ID"]}' | python3 -m json.tool
```

Keep the raw response. The `result` field can itself be a JSON string.

## Reference generation fails

Confirm:

- supported audio extension;
- file is not empty;
- upload size is below `MAX_UPLOAD_MB`;
- project `reference_path` exists;
- the API receives multipart field `reference_audio`;
- `audio_cover_strength` is between 0 and 1.

Test first with a short 44.1kHz WAV whose rights are clear. Avoid debugging with
a very long compressed reference.

## pymss alias is missing

```bash
PYMSS_USER_MODELS="$PWD/data/pymss/user_models.json" \
  .venv-pymss/bin/pymss list --user-only
```

Register again:

```bash
./scripts/setup_pymss_model.sh \
  /path/to/MelBandRoformer4StemFTLarge.ckpt \
  /path/to/config.yaml
```

Do not choose a similarly named `ver2` checkpoint as a substitute.

## pymss falls back from MLX

Read the job log for a stored MLX backend error. Verify:

```bash
.venv-pymss/bin/python - <<'PY'
import mlx.core as mx
import pymss
print(mx.default_device())
print(pymss.__file__)
PY
```

A fallback can be caused by a specific model operation unsupported by the
installed MLX/pymss combination. Record the exact versions from:

```text
data/environment/pymss-freeze.txt
```

Before changing code, confirm `pymss==${PYMSS_VERSION:-2.1.3}` and test the same fixed command in a terminal.

## Four stem files are generated but Workbench says one is missing

List the raw files:

```bash
find data/projects -path '*/stems/raw/*' -type f -name '*.wav' -print
```

The discovery layer expects filenames containing the words:

```text
drums
bass
other
vocals
```

If a new pymss version changes names, adjust only
`PymssRunner.discover_stems()` and add a unit test with the new layout.

## Separation output sounds worse than the prior pymss run

Compare all of these:

- exact checkpoint SHA-256;
- exact `config.yaml`;
- pymss version;
- backend (`mlx`, not accidental MPS fallback);
- config batch/overlap behavior;
- input sample and format;
- normalization settings.

The Workbench does not pass speed-oriented overlap overrides. It preserves the
model's supplied configuration because listening quality selected this model.

## Export fails

Check `ffmpeg`:

```bash
ffmpeg -version
ffprobe -hide_banner path/to/file.wav
```

The export log contains the exact argv. A failed export is built in a `.stage`
directory and does not replace the previous completed export.

## Browser cannot play audio

Try the media URL directly from developer tools. Confirm the file exists and is
inside `data/` or `output/`. The route rejects paths outside these roots.

Safari/Chrome should play ordinary WAV. If an upstream WAV uses an unusual
codec, the DAW export conversion may still work; keep the original for analysis.

## Port conflict

```bash
lsof -nP -iTCP:8001 -sTCP:LISTEN
lsof -nP -iTCP:8787 -sTCP:LISTEN
```

Change both the bind port and corresponding base URL in `.env`, then restart.
Do not bind to `0.0.0.0` unless authentication, CSRF, upload policy, and network
threats have been designed explicitly.

## Reset only one environment

Workbench:

```bash
rm -rf .venv-app
uv venv --python 3.12 .venv-app
uv pip install --python .venv-app/bin/python -e '.[dev]'
```

pymss:

```bash
rm -rf .venv-pymss
uv venv --python 3.12 .venv-pymss
uv pip install --python .venv-pymss/bin/python \
  "pymss==${PYMSS_VERSION:-2.1.3}" "huggingface_hub>=0.34,<2"
./scripts/setup_pymss_model.sh /path/model.ckpt /path/config.yaml
```

ACE-Step:

```bash
rm -rf vendor/ACE-Step-1.5/.venv
(cd vendor/ACE-Step-1.5 && uv sync --python 3.12)
```

Never delete `models/`, `data/`, or `output/` as a generic dependency fix.
