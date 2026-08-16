from pathlib import Path

import pytest

from workbench.utils import ensure_within, relative_media_url, slugify


def test_slugify_keeps_japanese_and_normalizes_separators() -> None:
    assert slugify("  少女レイ / Draft 01  ") == "少女レイ-draft-01"


def test_ensure_within_accepts_child(tmp_path: Path) -> None:
    root = tmp_path / "data"
    child = root / "projects" / "a.wav"
    child.parent.mkdir(parents=True)
    child.write_bytes(b"x")
    assert ensure_within(child, root, must_exist=True) == child.resolve()


def test_ensure_within_rejects_parent_escape(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.mkdir()
    outside = tmp_path / "secret.wav"
    outside.write_bytes(b"x")
    with pytest.raises(ValueError):
        ensure_within(root / ".." / "secret.wav", root, must_exist=True)


def test_ensure_within_rejects_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "data"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    target = outside / "secret.wav"
    target.write_bytes(b"x")
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        ensure_within(root / "link" / "secret.wav", root, must_exist=True)


def test_relative_media_url_encodes_parts(tmp_path: Path) -> None:
    data = tmp_path / "data"
    output = tmp_path / "output"
    path = data / "日本 語" / "mix.wav"
    path.parent.mkdir(parents=True)
    output.mkdir()
    path.write_bytes(b"x")
    assert relative_media_url(path, data, output) == "/media/data/%E6%97%A5%E6%9C%AC%20%E8%AA%9E/mix.wav"
