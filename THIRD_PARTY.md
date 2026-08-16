# Third-party components

No model weights or upstream source trees are included in this archive. Setup
scripts download them from their respective projects.

## ACE-Step 1.5

- Project: `ace-step/ACE-Step-1.5`
- Default source pin: `v0.1.8`
- Upstream license: MIT
- Models have their own repository/model-card terms. Inspect the downloaded
  model cards before redistribution or commercial release.

## pymss

- Project: `pymss-project/pymss`
- Installation: PyPI package `pymss==2.1.3`
- This exact pin is required by the Workbench custom-model registry adapter
  (`register`, `list --user-only`, and `unregister`). Do not downgrade to 2.0.14
  without replacing and retesting that adapter.
- Upstream license: MIT
- The actual installed dependency snapshot is written to
  `data/environment/pymss-freeze.txt`.

## MelBandRoformer4StemFTLarge

- Repository: `SYH99999/MelBandRoformer4StemFTLarge`
- Pinned revision:
  `c51bfb54a06e2d96757aff4fd9345aa78a431727`
- Exact weight:
  `MelBandRoformer4StemFTLarge.ckpt`
- Configuration: `config.yaml`
- Model card currently declares Apache-2.0.
- Preserve the repository's license and model card with redistributed weights.
- This Workbench refuses to silently substitute the similarly named `ver2`
  checkpoint.

## FFmpeg

Installed separately through Homebrew. FFmpeg's effective licensing depends on
its build configuration. Check `ffmpeg -L` and Homebrew metadata before
redistributing binaries.

## Python and JavaScript dependencies

They are not vendored in this archive. `pyproject.toml`, ACE-Step's upstream
`uv.lock`, and the generated freeze files define the installed environment.
Each dependency retains its own license.

## Generated media

Software/model licenses do not by themselves settle copyright, neighboring
rights, performer rights, likeness rights, or distribution-platform rules for
a particular generated track. Keep records of references and review intended
uses independently.
