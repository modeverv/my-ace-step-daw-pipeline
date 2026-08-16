from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx

from workbench.utils import audio_mime


ProgressCallback = Callable[[float, str], Awaitable[None]]


class AceStepError(RuntimeError):
    pass


def unwrap_response(payload: Any) -> Any:
    """Unwrap ACE-Step's ``{data, code, error}`` response envelope."""

    if not isinstance(payload, dict):
        raise AceStepError(f"unexpected ACE-Step response type: {type(payload).__name__}")
    code = payload.get("code", 200)
    if code != 200:
        raise AceStepError(str(payload.get("error") or f"ACE-Step API error code {code}"))
    if payload.get("error"):
        raise AceStepError(str(payload["error"]))
    return payload.get("data")


def parse_task_result(task: dict[str, Any]) -> list[dict[str, Any]]:
    result = task.get("result")
    if result in (None, ""):
        return []
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError as exc:
            raise AceStepError(f"ACE-Step result is not valid JSON: {result[:500]}") from exc
    if isinstance(result, dict):
        result = [result]
    if not isinstance(result, list) or not all(isinstance(item, dict) for item in result):
        raise AceStepError(f"unexpected ACE-Step result payload: {type(result).__name__}")
    return result


def _multipart_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


class AceStepClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        request_timeout: float = 120.0,
    ):
        headers: dict[str, str] = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers=headers,
            timeout=httpx.Timeout(request_timeout, connect=15.0),
            follow_redirects=True,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _json_request(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> Any:
        try:
            response = await self._client.request(method, url, **kwargs)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise AceStepError(f"ACE-Step request failed: {method} {url}: {exc}") from exc
        return unwrap_response(payload)

    async def health(self) -> Any:
        try:
            response = await self._client.get("/health", timeout=5.0)
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, dict) and "code" in payload:
                return unwrap_response(payload)
            return payload
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise AceStepError(f"ACE-Step health check failed: {exc}") from exc

    async def models(self) -> Any:
        return await self._json_request("GET", "/v1/models")

    async def stats(self) -> Any:
        return await self._json_request("GET", "/v1/stats")

    async def submit(
        self,
        parameters: dict[str, Any],
        *,
        reference_audio: Path | None = None,
    ) -> str:
        filtered = {key: value for key, value in parameters.items() if value is not None}
        if reference_audio is None:
            data = await self._json_request("POST", "/release_task", json=filtered)
        else:
            if not reference_audio.is_file():
                raise AceStepError(f"reference audio does not exist: {reference_audio}")
            form = {key: _multipart_value(value) for key, value in filtered.items()}
            with reference_audio.open("rb") as source:
                files = {
                    "reference_audio": (
                        reference_audio.name,
                        source,
                        audio_mime(reference_audio),
                    )
                }
                data = await self._json_request(
                    "POST",
                    "/release_task",
                    data=form,
                    files=files,
                )
        if not isinstance(data, dict) or not data.get("task_id"):
            raise AceStepError(f"ACE-Step did not return task_id: {data!r}")
        return str(data["task_id"])

    async def query(self, task_id: str) -> dict[str, Any]:
        data = await self._json_request(
            "POST",
            "/query_result",
            json={"task_id_list": [task_id]},
        )
        if not isinstance(data, list):
            raise AceStepError(f"unexpected query_result data: {data!r}")
        for item in data:
            if isinstance(item, dict) and str(item.get("task_id")) == task_id:
                return item
        if len(data) == 1 and isinstance(data[0], dict):
            return data[0]
        raise AceStepError(f"task {task_id} not found in query_result")

    async def wait(
        self,
        task_id: str,
        *,
        timeout_seconds: float,
        poll_seconds: float,
        progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        started = time.monotonic()
        poll_count = 0
        while True:
            task = await self.query(task_id)
            status = int(task.get("status", 0))
            if status == 1:
                if progress:
                    await progress(0.78, "ACE-Step generation completed")
                return task
            if status == 2:
                detail = task.get("error") or task.get("message") or task.get("result")
                raise AceStepError(f"ACE-Step task failed: {detail}")
            if time.monotonic() - started >= timeout_seconds:
                raise TimeoutError(f"ACE-Step task timed out after {timeout_seconds:.0f}s: {task_id}")
            poll_count += 1
            if progress:
                # The upstream API does not expose precise diffusion progress.
                estimate = min(0.72, 0.12 + poll_count * 0.015)
                await progress(estimate, f"ACE-Step running ({poll_count} polls)")
            await asyncio.sleep(poll_seconds)

    async def download(self, file_url: str, destination: Path) -> None:
        if not file_url:
            raise AceStepError("ACE-Step result has no audio file URL")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            async with self._client.stream("GET", file_url) as response:
                response.raise_for_status()
                with temporary.open("wb") as target:
                    async for chunk in response.aiter_bytes():
                        target.write(chunk)
            if temporary.stat().st_size == 0:
                raise AceStepError(f"downloaded empty audio file: {file_url}")
            temporary.replace(destination)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

    async def generate(
        self,
        parameters: dict[str, Any],
        *,
        reference_audio: Path | None,
        output_dir: Path,
        timeout_seconds: float,
        poll_seconds: float,
        progress: ProgressCallback | None = None,
    ) -> tuple[str, list[dict[str, Any]], list[Path], dict[str, Any]]:
        if progress:
            await progress(0.05, "Submitting generation to ACE-Step")
        task_id = await self.submit(parameters, reference_audio=reference_audio)
        if progress:
            await progress(0.10, f"ACE-Step task queued: {task_id}")
        task = await self.wait(
            task_id,
            timeout_seconds=timeout_seconds,
            poll_seconds=poll_seconds,
            progress=progress,
        )
        records = parse_task_result(task)
        if not records:
            raise AceStepError(f"ACE-Step task succeeded without result records: {task_id}")

        output_dir.mkdir(parents=True, exist_ok=True)
        paths: list[Path] = []
        for index, record in enumerate(records, start=1):
            file_url = str(record.get("file") or "")
            destination = output_dir / f"take_{index:02d}.wav"
            await self.download(file_url, destination)
            paths.append(destination)
            if progress:
                fraction = 0.78 + 0.18 * index / len(records)
                await progress(fraction, f"Downloaded take {index}/{len(records)}")
        return task_id, records, paths, task
