from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


EXPECTED_FILENAME = "MelBandRoformer4StemFTLarge.ckpt"
EXPECTED_STEMS = ("drums", "bass", "other", "vocals")


def _declared_instruments(text: str) -> set[str]:
    """Read either inline YAML lists or indented ``- item`` instrument lists."""

    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(\s*)instruments\s*:\s*(.*?)\s*$", line)
        if not match:
            continue
        indent = len(match.group(1).replace("\t", "    "))
        remainder = match.group(2)
        if remainder:
            return {
                token.lower()
                for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]*", remainder)
            }

        values: set[str] = set()
        for following in lines[index + 1 :]:
            if not following.strip() or following.lstrip().startswith("#"):
                continue
            following_indent = len(following) - len(following.lstrip(" \t"))
            if following_indent < indent:
                break
            item = re.match(r"^\s*-\s*['\"]?([A-Za-z][A-Za-z0-9_-]*)", following)
            if item:
                # YAML permits block-sequence items at the same indentation as
                # their parent key (PyYAML's own default_flow_style=False
                # output does this), not just deeper. Accept both styles.
                values.add(item.group(1).lower())
                continue
            if following_indent <= indent:
                # A sibling key at (or above) the "instruments:" indent ends
                # the block; stop scanning.
                break
        return values
    return set()


def verify_config(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    if not re.search(r"^\s*num_stems:\s*4\s*(?:#.*)?$", text, flags=re.MULTILINE):
        raise ValueError(f"{path}: expected num_stems: 4")

    instruments = _declared_instruments(text)
    missing = [stem for stem in EXPECTED_STEMS if stem not in instruments]
    if missing:
        raise ValueError(
            f"{path}: expected instruments missing: {missing}; declared={sorted(instruments)}"
        )
    return {
        "num_stems": 4,
        "instruments": list(EXPECTED_STEMS),
    }


def verify_assets(weight: Path, config: Path) -> dict[str, object]:
    weight = weight.expanduser().resolve(strict=False)
    config = config.expanduser().resolve(strict=False)
    if weight.name != EXPECTED_FILENAME:
        raise ValueError(
            f"Refusing substituted checkpoint {weight.name!r}; expected {EXPECTED_FILENAME!r}"
        )
    if not weight.is_file() or weight.stat().st_size <= 0:
        raise ValueError(f"checkpoint is missing or empty: {weight}")
    if not config.is_file() or config.stat().st_size <= 0:
        raise ValueError(f"config is missing or empty: {config}")

    contract = verify_config(config)
    contract.update(
        {
            "weight": str(weight),
            "weight_bytes": weight.stat().st_size,
            "config": str(config),
            "config_bytes": config.stat().st_size,
        }
    )
    return contract


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify the fixed pymss model contract")
    parser.add_argument("--weight", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()

    try:
        contract = verify_assets(args.weight, args.config)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
