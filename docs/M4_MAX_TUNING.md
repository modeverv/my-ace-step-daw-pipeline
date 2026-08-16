# M4 Max Tuning

## Baseline

The default configuration favors quality and stable long sessions on an
M4 Max with large unified memory:

```text
ACE-Step backend: MLX
Draft DiT: acestep-v15-xl-turbo
Draft steps: 8
Quality DiT: acestep-v15-xl-sft
Quality steps: 50
LM: acestep-5Hz-lm-4B
ACE offload: false
ACE API workers: 1
ACE queue workers: 1
Workbench heavy-job workers: 1
pymss version: 2.1.3
pymss device: mlx
pymss model: MelBandRoformer4StemFTLarge.ckpt
```

Do not “optimize” before one complete workflow succeeds.

## Why one heavyweight job at a time

Unified memory is abundant but shared by:

- macOS and graphical applications
- ACE-Step DiT
- ACE-Step 4B LM
- VAE/text encoder
- pymss RoFormer weights and activations
- DAW and ACE Studio
- audio buffers and file cache

Concurrent generation and separation can increase memory pressure and make
latency less predictable. A serial queue is usually better for unattended
batching: queue several jobs in the browser and let them finish in order.

## Measurement sheet

Record actual values on the target Mac.

Measured 2026-08-16 on the target M4 Max (128GB unified memory), macOS
Darwin arm64, with `ACESTEP_NO_INIT=false` (models already warm from
startup) and every job run strictly one at a time through the Workbench
queue (verified: no two jobs were ever `running` simultaneously across a
5-job back-to-back submission). Wall time is job-log `start` to
`succeeded`, i.e. actual queued+processing time with zero idle gap between
consecutive queued jobs (each job's `start` timestamp equals the prior
job's `succeeded` timestamp).

| Test | Duration | Batch | Profile | Wall time | Peak memory | Notes |
|---|---:|---:|---|---:|---:|---|
| Draft | 10s | 1 | XL Turbo / 8 | 46s | not sampled | First smoke run measured 13.21s of pure ACE-Step generation (LM 7.89s + DiT 5.32s); the 46s figure includes API-side queueing/decode/save/download overhead on top of that. |
| Draft | 60s | 2 | XL Turbo / 8 | 313s (~5.2s/s of audio incl. batch=2) | not sampled | |
| Quality | 10s | 1 | XL SFT / 50 | 323s | not sampled | 50 inference steps dominates; short audio duration barely matters at this step count. |
| Quality | 60s | 1 | XL SFT / 50 | 676s (~11.3s/s of audio) | not sampled | |
| Draft | 180s ("full song" proxy) | 1 | XL Turbo / 8 | 467s (~2.6s/s of audio) | not sampled | Used in place of a real full-length song; no licensed long track was available for this run. |
| Separation | 60s | 1 | 4-stem MLX | 206s (RTF ≈ 2.3–3.5x observed in the pymss log) | not sampled | Input was the Quality/60s candidate above. |
| Separation | 180s ("full song" proxy) | 1 | 4-stem MLX | 410s | not sampled | Input was the Draft/180s candidate above. |

Peak memory was **not** captured with continuous sampling during these
runs (no `vm_stat`/`ps` loop was attached while jobs executed) — only a
point-in-time snapshot was taken afterward, with all three ACE-Step models
resident: the `acestep-api` worker process showed ~1.14GB RSS via `ps`,
which undercounts true usage since MLX/Metal GPU buffers are not fully
reflected in process RSS on Apple Silicon. Treat the "not sampled" cells as
an open item for a future tuning pass — attach `vm_stat 1` or
`ps -axo pid,rss,command` in a loop for the duration of a job before
trusting any specific peak-memory number. No thermal throttling or failures
were observed across five sequential generations plus two separations.

Measure wall time:

```bash
time make smoke-generate
```

Observe process memory and pressure:

```bash
memory_pressure
vm_stat 1
ps -axo pid,rss,command | grep -E 'acestep|uvicorn|pymss'
```

Observe temperature/power with a trusted local tool when available. Do not add a
kernel extension solely for this project.

## Safe tuning order

### 1. Candidate batch size

Start with:

```text
draft takes: 2
quality takes: 1
```

Increase draft batch size only after 60-second generation is stable. A higher
batch can improve throughput but also increases peak memory and makes a failed
request more expensive.

### 2. Duration

Search arrangement with 20–60 second candidates before repeatedly generating
full-length tracks. Once prompt, lyrics structure, seed, BPM, and key are useful,
move to longer generation.

### 3. Quality steps

Keep the supplied profile at 50 steps until listening tests justify another
value. More steps do not automatically mean proportionally better music and
consume much more time.

### 4. pymss batch/overlap

The chosen model's supplied configuration (`inference.batch_size: 4`,
`num_overlap: 4`, no output normalization) is the quality baseline. Preserve it
initially because the user selected this model by listening result.

Only after a repeatable separation succeeds:

1. Duplicate the config to a clearly named experimental file.
2. Change one inference parameter.
3. Register a separate alias.
4. Compare leakage, transients, phase, and processing time.
5. Never replace the original alias silently.

If memory errors occur, lower `inference.batch_size` before changing overlap.
Reducing overlap can increase speed but can worsen boundary artifacts.

### 5. Offload

Keep all ACE offload switches false on the high-memory M4 Max. Enable offload
only after an actual out-of-memory condition is reproduced. Offload generally
trades memory for latency and can make timing less predictable.

## macOS application coexistence

For maximum throughput:

- close unused browser tabs that hold large WebGPU or video contexts;
- avoid running local LLM inference at the same time;
- pause DAW sample-library scans;
- keep enough disk free for model snapshots and WAV intermediates;
- use an internal SSD or fast APFS volume for `data/` and `models/`.

It is fine to keep the DAW open while reviewing short candidates. For long
quality generation or full-song separation, close memory-heavy instruments if
memory pressure becomes yellow/red.

## Model residency

ACE-Step remains as a long-lived API so its generation models can stay warm.
pymss is launched as a short-lived process per job so its separation model can
be released after completion. This asymmetry is deliberate.

## Flash attention

`.env.example` sets:

```text
ACESTEP_USE_FLASH_ATTENTION=true
```

Treat this as an upstream-supported preference, not a guarantee. If the pinned
ACE-Step/MLX combination logs an incompatibility, reproduce it, switch the flag
off, and record the result. Do not patch upstream attention code first.

## Stability target

Before increasing throughput, complete:

1. three draft jobs,
2. one quality job,
3. one full-song separation,
4. one export,
5. stop/start,
6. another draft job,

without stale jobs, missing audio, memory-pressure termination, or corrupt
output. That is the operational baseline.
