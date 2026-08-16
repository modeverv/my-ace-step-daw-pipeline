from __future__ import annotations

import asyncio
import os
import re
import shutil
from pathlib import Path
from typing import Final

from workbench.utils import ensure_within


EXPECTED_STEMS: Final[tuple[str, ...]] = ("drums", "bass", "other", "vocals")


class PymssError(RuntimeError):
    pass


class PymssRunner:
    def __init__(
        self,
        *,
        executable: Path,
        model_alias: str,
        device: str,
        registry_file: Path,
        data_root: Path,
        timeout_seconds: float,
    ):
        self.executable = executable
        self.model_alias = model_alias
        self.device = device
        self.registry_file = registry_file
        self.data_root = data_root
        self.timeout_seconds = timeout_seconds

    def build_command(self, input_audio: Path, raw_output_dir: Path) -> list[str]:
        source = ensure_within(input_audio, self.data_root, must_exist=True)
        target = ensure_within(raw_output_dir, self.data_root)
        return [
            str(self.executable),
            "infer",
            self.model_alias,
            "-i",
            str(source),
            "-o",
            str(target),
            "--save-as-folder",
            "--device",
            self.device,
            "--format",
            "wav",
        ]

    @staticmethod
    def discover_stems(raw_output_dir: Path) -> dict[str, Path]:
        files = [path for path in raw_output_dir.rglob("*.wav") if path.is_file()]
        if not files:
            raise PymssError(f"pymss created no WAV files under {raw_output_dir}")

        found: dict[str, Path] = {}
        for stem in EXPECTED_STEMS:
            exact: list[Path] = []
            fuzzy: list[Path] = []
            for path in files:
                name = path.stem.lower()
                tokens = [token for token in re.split(r"[^a-z0-9]+", name) if token]
                if name == stem or path.parent.name.lower() == stem:
                    exact.append(path)
                elif stem in tokens:
                    fuzzy.append(path)
            candidates = exact or fuzzy
            if candidates:
                found[stem] = sorted(
                    candidates,
                    key=lambda item: (len(item.parts), len(item.name), str(item)),
                )[0]

        missing = [stem for stem in EXPECTED_STEMS if stem not in found]
        if missing:
            listing = "\n".join(str(path) for path in files[:100])
            raise PymssError(
                f"missing expected stems {missing}; generated WAV files:\n{listing}"
            )
        return found

    async def separate(
        self,
        *,
        input_audio: Path,
        raw_output_dir: Path,
        normalized_output_dir: Path,
        log_path: Path,
    ) -> dict[str, Path]:
        if not self.executable.is_file():
            raise PymssError(f"pymss executable not found: {self.executable}")
        raw_output_dir.mkdir(parents=True, exist_ok=True)
        normalized_output_dir.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        command = self.build_command(input_audio, raw_output_dir)

        environment = os.environ.copy()
        environment["PYMSS_USER_MODELS"] = str(self.registry_file)

        with log_path.open("ab") as log:
            log.write(("\n$ " + " ".join(command) + "\n").encode())
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=log,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(self.data_root.parent),
                env=environment,
            )
            try:
                return_code = await asyncio.wait_for(
                    process.wait(),
                    timeout=self.timeout_seconds,
                )
            except asyncio.CancelledError:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=10)
                except TimeoutError:
                    process.kill()
                    await process.wait()
                raise
            except TimeoutError:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=10)
                except TimeoutError:
                    process.kill()
                    await process.wait()
                raise TimeoutError(
                    f"pymss separation timed out after {self.timeout_seconds:.0f}s"
                ) from None

        if return_code != 0:
            raise PymssError(
                f"pymss exited with code {return_code}; see {log_path}"
            )

        discovered = self.discover_stems(raw_output_dir)
        normalized: dict[str, Path] = {}
        for stem, source in discovered.items():
            destination = normalized_output_dir / f"{stem}.wav"
            shutil.copy2(source, destination)
            normalized[stem] = destination
        return normalized
