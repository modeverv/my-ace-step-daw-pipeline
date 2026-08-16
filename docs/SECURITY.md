# Security Model

## Intended deployment

This application is intended for one trusted user on one Mac.

```text
WORKBENCH_BIND=127.0.0.1
ACESTEP_API_HOST=127.0.0.1
```

It is not hardened for LAN, shared workstation, reverse proxy, or internet
deployment.

## Threats addressed

### Arbitrary command execution

The browser cannot submit a shell command. Every operating-system action is a
fixed argument vector:

```text
pymss infer ...
ffmpeg ...
open -R <validated path>
open -a "ACE Studio"
```

No service function uses `shell=True`.

### Path traversal

Server-generated IDs determine storage paths. Uploaded filenames are used only
to validate an audio suffix. Every path passed to media serving or subprocesses
is canonicalized and checked under `data/` or `output/`.

Existing symlinks are resolved, preventing a symlink inside `data/` from
escaping to another part of the filesystem.

### Accidental network exposure

Both services bind to loopback. The repository does not include a reverse proxy
or sharing mode.

### Partial output replacement

Stem separation keeps prior successful stems while writing a job-specific stage,
and swaps only after all four names are verified. DAW export is staged and then
atomically moved into place. A failed conversion does not overwrite the previous
completed export.

### Unbounded upload

Uploads stream in 1MiB blocks and stop at `MAX_UPLOAD_MB`.

## Threats not addressed

- another local user with access to the same macOS account;
- malware already running as the user;
- malicious model weights or Python packages;
- adversarial audio files targeting ffmpeg/libsndfile;
- CSRF after exposing the port to a browser from an untrusted site;
- authentication and authorization;
- multi-user data isolation;
- sandboxing ACE-Step, pymss, ffmpeg, or model code;
- copyright, likeness, or training-data provenance.

## Model and package trust

Model checkpoints and Python packages execute or influence complex native code.
Use only the pinned repositories and inspect changed hashes before updating.

The selected pymss checkpoint is downloaded from a pinned Hugging Face revision.
The setup records SHA-256 in `download-manifest.json`. Preserve that manifest
for reproducibility.

## Before LAN exposure

Do not merely change `127.0.0.1` to `0.0.0.0`. At minimum, add:

1. authentication;
2. CSRF protection;
3. strict CORS;
4. TLS through a trusted reverse proxy;
5. per-user authorization;
6. smaller upload limits;
7. file-type content inspection;
8. rate and concurrency limits;
9. subprocess sandboxing;
10. explicit path and log redaction;
11. security tests;
12. a policy for references and generated media.

The supplied architecture deliberately avoids pretending these controls exist.
