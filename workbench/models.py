from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


ReviewStatus = Literal["unreviewed", "starred", "kept", "rejected"]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("project name cannot be blank")
        return stripped


class GenerationRequest(BaseModel):
    profile: str = "draft"
    prompt: str = Field(default="", max_length=20_000)
    lyrics: str = Field(default="", max_length=100_000)
    vocal_language: str = Field(default="ja", min_length=2, max_length=16)
    duration: float = Field(default=60, ge=10, le=600)
    bpm: int | None = Field(default=None, ge=30, le=300)
    key_scale: str = Field(default="", max_length=64)
    time_signature: str = Field(default="4", max_length=16)
    batch_size: int = Field(default=2, ge=1, le=8)
    use_random_seed: bool = True
    seed: int = Field(default=-1, ge=-1, le=2_147_483_647)
    reference_strength: float = Field(default=0.2, ge=0.0, le=1.0)
    audio_format: Literal["wav"] = "wav"

    @field_validator("prompt", "lyrics", "key_scale", "time_signature")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return value.strip()


class CandidatePatch(BaseModel):
    status: ReviewStatus | None = None
    note: str | None = Field(default=None, max_length=20_000)


class RevealRequest(BaseModel):
    target: Literal["candidate", "stems", "export"] = "candidate"
