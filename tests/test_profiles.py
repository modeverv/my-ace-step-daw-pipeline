from pathlib import Path

from workbench.profiles import load_profiles


def test_load_default_profiles() -> None:
    root = Path(__file__).resolve().parents[1]
    profiles = load_profiles(root / "config" / "profiles.toml")
    assert profiles.get("draft").model == "acestep-v15-xl-turbo"
    assert profiles.get("draft").inference_steps == 8
    assert profiles.get("quality").model == "acestep-v15-xl-sft"
    assert profiles.get("quality").inference_steps == 50
    assert profiles.limits.max_batch_size == 8
