from pathlib import Path

import pytest

from tools.pymss_contract import EXPECTED_FILENAME, verify_assets, verify_config


def test_inline_instruments_config(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(
        """
model:
  num_stems: 4
training:
  instruments: ['drums', 'bass', 'other', 'vocals']
""".strip()
        + "\n",
        encoding="utf-8",
    )
    contract = verify_config(config)
    assert contract["num_stems"] == 4
    assert contract["instruments"] == ["drums", "bass", "other", "vocals"]


def test_block_instruments_config(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(
        """
model:
  num_stems: 4
training:
  instruments:
    - drums
    - bass
    - other
    - vocals
""".strip()
        + "\n",
        encoding="utf-8",
    )
    assert verify_config(config)["num_stems"] == 4


def test_same_indent_block_instruments_config(tmp_path: Path) -> None:
    # pymss's own training configs (e.g. the real MelBandRoformer4StemFTLarge
    # config.yaml) emit block-sequence items at the SAME indentation as the
    # "instruments:" key rather than indented further, which is valid YAML.
    config = tmp_path / "config.yaml"
    config.write_text(
        """
model:
  num_stems: 4
training:
  batch_size: 1
  instruments:
  - drums
  - bass
  - other
  - vocals
  lr: 1.0
""".strip()
        + "\n",
        encoding="utf-8",
    )
    contract = verify_config(config)
    assert contract["num_stems"] == 4
    assert contract["instruments"] == ["drums", "bass", "other", "vocals"]


def test_assets_reject_substituted_checkpoint(tmp_path: Path) -> None:
    weight = tmp_path / "MelBandRoformer4StemFTLarge_ver2.ckpt"
    weight.write_bytes(b"weight")
    config = tmp_path / "config.yaml"
    config.write_text(
        "model:\n  num_stems: 4\ntraining:\n  instruments: [drums, bass, other, vocals]\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Refusing substituted checkpoint"):
        verify_assets(weight, config)


def test_assets_accept_exact_checkpoint(tmp_path: Path) -> None:
    weight = tmp_path / EXPECTED_FILENAME
    weight.write_bytes(b"weight")
    config = tmp_path / "config.yaml"
    config.write_text(
        "model:\n  num_stems: 4\ntraining:\n  instruments: [drums, bass, other, vocals]\n",
        encoding="utf-8",
    )
    contract = verify_assets(weight, config)
    assert contract["weight_bytes"] == 6
