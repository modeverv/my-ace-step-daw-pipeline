from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class GenerationProfile:
    name: str
    label: str
    model: str
    inference_steps: int
    thinking: bool
    use_cot_caption: bool
    use_cot_language: bool
    constrained_decoding: bool
    lm_temperature: float
    lm_top_p: float
    description: str

    def api_parameters(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "inference_steps": self.inference_steps,
            "thinking": self.thinking,
            "use_cot_caption": self.use_cot_caption,
            "use_cot_language": self.use_cot_language,
            "constrained_decoding": self.constrained_decoding,
            "lm_temperature": self.lm_temperature,
            "lm_top_p": self.lm_top_p,
        }


@dataclass(frozen=True, slots=True)
class ProfileLimits:
    min_duration: int
    max_duration: int
    max_batch_size: int
    default_duration: int
    default_batch_size: int
    default_reference_strength: float


@dataclass(frozen=True, slots=True)
class ProfileSet:
    profiles: dict[str, GenerationProfile]
    limits: ProfileLimits

    def get(self, name: str) -> GenerationProfile:
        try:
            return self.profiles[name]
        except KeyError as exc:
            raise ValueError(f"unknown generation profile: {name}") from exc


def load_profiles(path: Path) -> ProfileSet:
    with path.open("rb") as source:
        raw = tomllib.load(source)

    limits_raw = raw.pop("limits")
    profiles: dict[str, GenerationProfile] = {}
    for name, values in raw.items():
        profiles[name] = GenerationProfile(name=name, **values)

    limits = ProfileLimits(**limits_raw)
    if not profiles:
        raise ValueError("at least one generation profile is required")
    if limits.min_duration > limits.default_duration:
        raise ValueError("default_duration must be >= min_duration")
    if limits.default_duration > limits.max_duration:
        raise ValueError("default_duration must be <= max_duration")
    return ProfileSet(profiles=profiles, limits=limits)
