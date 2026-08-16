# Architecture

## 1. Purpose

ACE Music Workbench is a localhost-only orchestration layer. It does not replace
ACE-Step, pymss, a DAW, or ACE Studio. It gives those tools a stable boundary and
records enough metadata to repeat a useful result.

```text
Browser :8787
    │
    ▼
FastAPI Workbench
    ├─ SQLite: projects / candidates / jobs
    ├─ data/: references / generated WAV / stems / logs
    ├─ one in-process async job queue
    │
    ├─ HTTP -> ACE-Step REST API :8001
    │             └─ MLX / XL Turbo / XL SFT / 4B LM
    │
    ├─ argv -> .venv-pymss/bin/pymss
    │             └─ MLX / MelBandRoformer4StemFTLarge.ckpt
    │
    └─ argv -> ffmpeg
                  └─ 44.1kHz stereo float WAV
                         │
                         ▼
                       output/
                         ├─ DAW
                         └─ ACE Studio
```

## 2. Process boundaries

### 2.1 ACE-Step process

- Source: `vendor/ACE-Step-1.5`
- Python environment: `vendor/ACE-Step-1.5/.venv`
- Port: `127.0.0.1:8001`
- Entry point: `uv run acestep-api`
- Accelerator path: MLX on Apple Silicon
- Models are loaded from the shared `models/acestep/` directory.
- The upstream checkout is treated as read-only.

The Workbench communicates only through the documented REST boundary:

```text
GET  /health
GET  /v1/models
POST /release_task
POST /query_result
GET  /v1/audio?path=...
```

`workbench/services/acestep.py` owns every compatibility detail. Route handlers
must not construct ACE-Step requests directly.

### 2.2 Workbench process

- Python environment: `.venv-app`
- Port: `127.0.0.1:8787`
- Framework: FastAPI
- UI: Jinja shell + static vanilla JavaScript
- State: SQLite WAL
- Queue: one in-process `asyncio.Queue` worker

Only one heavyweight job is executed at a time. This is intentional. ACE-Step
and pymss both consume unified memory and accelerator resources; serializing them
makes long sessions predictable and avoids transient memory pressure.

### 2.3 pymss process

- Python environment: `.venv-pymss`
- Invocation: one CLI subprocess per separation job
- Device: `mlx`
- Registered alias: `melband_4stem_ft_large`
- Exact checkpoint: `MelBandRoformer4StemFTLarge.ckpt`
- Expected output: `drums`, `bass`, `other`, `vocals`

The subprocess exits after each separation. This releases model references and
reduces the chance that ACE-Step and pymss keep both large model sets resident.

### 2.4 ffmpeg process

ffmpeg is used only at export time. It does not normalize, EQ, compress, limit,
or master. It converts all DAW-facing WAV files to:

```text
sample rate: 44100 Hz
channels: 2
codec: pcm_f32le
timeline: start at 0 seconds
```

## 3. Environment separation

The three environments must remain separate.

```text
vendor/ACE-Step-1.5/.venv/
  upstream dependencies and upstream uv.lock

.venv-app/
  FastAPI, HTTP client, DB/UI orchestration, tests

.venv-pymss/
  pymss, MLX separation backend, Hugging Face downloader
```

Reasons:

1. ACE-Step and pymss can require different PyTorch, transformers, MLX, or audio
   dependency versions.
2. Upstream `uv.lock` remains authoritative for ACE-Step.
3. A pymss update cannot silently invalidate ACE-Step.
4. Workbench updates remain small and quick.
5. Failure recovery can recreate one environment without deleting the others.

## 4. Data model

### Project

A project is the durable unit selected in the sidebar.

```text
id
name
slug
reference_path?
created_at
updated_at
```

Only one reference file is active per project in the first version. Uploads are
immutable and receive unique IDs. Changing the active reference does not remove
bytes used by queued jobs or rewrite previous candidate metadata; each generated
candidate records the exact reference path used at generation time.

### Candidate

A candidate is one audio take returned by ACE-Step.

```text
id
project_id
review_status: unreviewed | starred | kept | rejected
note
profile
model
prompt
lyrics
request_json
metadata_json
audio_path
stems_dir?
export_path?
created_at
updated_at
```

Batch generation creates one candidate row per returned take.

### Job

A job is an auditable execution attempt.

```text
id
kind: generate | separate | export
project_id
candidate_id?
status: queued | running | succeeded | failed
progress
message
payload_json
log_path
created_at
updated_at
```

At startup, queued or running jobs left by an earlier process are marked failed.
They are not silently replayed because a replay can create duplicate outputs.

## 5. Filesystem model

```text
data/
├── workbench.sqlite3
├── logs/jobs/<job-id>.log
├── pymss/user_models.json
└── projects/<project-id>/
    ├── reference/<upload-id>.<ext>
    └── generations/<generation-job-id>/<candidate-id>/
        ├── mix.wav
        └── stems/
            ├── raw/          # exact pymss output layout
            └── normalized/
                ├── drums.wav
                ├── bass.wav
                ├── other.wav
                └── vocals.wav

output/
└── <project-slug>__<project-short-id>/<candidate-id>/
    ├── 00_mix.wav
    ├── 00_mix_original.wav
    ├── 01_drums.wav
    ├── 02_bass.wav
    ├── 03_other.wav
    ├── 04_vocals.wav
    ├── prompt.txt
    ├── lyrics.txt
    ├── manifest.json
    └── README_IMPORT.txt
```

The raw pymss layout is preserved because CLI layout can change by version.
A discovery step maps actual filenames to the four canonical names.

## 6. Generation flow

```text
POST /api/projects/{id}/generate
  -> validate Pydantic request
  -> validate named profile
  -> create queued Job row
  -> enqueue job id
  -> worker marks running
  -> construct ACE-Step parameters
  -> POST /release_task
  -> poll /query_result
  -> parse result JSON string
  -> download every /v1/audio result
  -> create Candidate per take
  -> mark job succeeded
```

With a project reference, the request becomes multipart and uses the
`reference_audio` field. The strength control maps to
`audio_cover_strength`.

The stored request has two layers:

```json
{
  "ui": {
    "profile": "draft",
    "prompt": "...",
    "seed": -1
  },
  "ace_parameters": {
    "model": "acestep-v15-xl-turbo",
    "inference_steps": 8,
    "audio_duration": 60
  }
}
```

This preserves both user intent and the exact upstream request.

## 7. Separation flow

```text
POST /api/candidates/{id}/separate
  -> queue
  -> validate mix path is inside data/
  -> create candidate-local .stage-<job-id>/
  -> keep the previous successful stems while processing
  -> execute fixed argv vector
  -> wait with timeout
  -> discover 4 expected WAVs
  -> copy to canonical normalized names
  -> swap raw/normalized directories only after verification
  -> update candidate.stems_dir
```

There is no arbitrary command endpoint and no `shell=True`.

## 8. Export flow

```text
POST /api/candidates/{id}/export
  -> require all 4 canonical stems
  -> build <candidate>.stage directory
  -> preserve original mix
  -> ffmpeg-convert mix and stems with timeout
  -> write prompt, lyrics, manifest, import notes
  -> hash files
  -> atomically replace final output directory
```

A failed ffmpeg run leaves the prior completed export intact.

## 9. Path security

Every route or subprocess path follows this sequence:

1. Construct from server-owned IDs, never from an uploaded filename.
2. Resolve to an absolute canonical path.
3. Check it is under `data/` or `output/`.
4. Resolve existing symlinks.
5. Reject `..`, absolute-path escape, or symlink escape.
6. Pass it as one element in an argv list.

The app binds to loopback only. It is not designed for LAN or internet exposure.

## 10. Compatibility policy

When an upstream interface changes:

1. Reproduce against the pinned version first.
2. Inspect upstream `/docs`, `/v1/models`, CLI `--help`, and logs.
3. Fix only:
   - `workbench/services/acestep.py`
   - `workbench/services/pymss.py`
   - `scripts/start_acestep_api.sh`
   - `scripts/setup_pymss_model.sh`
4. Add a regression test.
5. Change the pin only in a dedicated update.
6. Never hide a missing model by silently selecting another model.
