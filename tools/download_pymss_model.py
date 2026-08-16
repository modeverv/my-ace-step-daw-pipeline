from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from huggingface_hub import snapshot_download

try:
    from tools.pymss_contract import EXPECTED_FILENAME, EXPECTED_STEMS, verify_assets
except ModuleNotFoundError:  # Direct script execution adds tools/ to sys.path.
    from pymss_contract import EXPECTED_FILENAME, EXPECTED_STEMS, verify_assets


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--weight", default=EXPECTED_FILENAME)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()

    if args.weight != EXPECTED_FILENAME:
        raise SystemExit(
            f"Refusing substituted checkpoint {args.weight!r}; expected {EXPECTED_FILENAME!r}"
        )

    destination = args.destination.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=args.repo,
        revision=args.revision,
        local_dir=str(destination),
        allow_patterns=[args.weight, args.config, "README*", "LICENSE*"],
    )

    weight = destination / args.weight
    config = destination / args.config
    if not weight.is_file() or weight.stat().st_size == 0:
        raise SystemExit(f"checkpoint download is missing or empty: {weight}")
    if not config.is_file():
        raise SystemExit(f"config download is missing: {config}")
    verify_assets(weight, config)

    manifest = {
        "repo": args.repo,
        "revision": args.revision,
        "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "weight": {
            "filename": args.weight,
            "bytes": weight.stat().st_size,
            "sha256": sha256_file(weight),
        },
        "config": {
            "filename": args.config,
            "bytes": config.stat().st_size,
            "sha256": sha256_file(config),
        },
        "expected_stems": list(EXPECTED_STEMS),
    }
    (destination / "download-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
