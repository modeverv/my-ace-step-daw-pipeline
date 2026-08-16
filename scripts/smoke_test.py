from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from workbench.settings import get_settings


def request_json(
    method: str,
    url: str,
    body: dict | None = None,
    timeout: float = 30,
) -> dict:
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"{method} {url}: HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"{method} {url}: {exc}") from exc


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    base = f"http://{settings.workbench_bind}:{settings.workbench_port}"

    health = request_json("GET", f"{base}/api/health")
    if not health.get("ok"):
        raise SystemExit(f"Workbench health failed: {health}")
    if not health.get("ace_step", {}).get("ok"):
        raise SystemExit(f"ACE-Step health failed: {health}")
    print("health: OK")

    models = request_json("GET", f"{base}/api/acestep/models")
    serialized = json.dumps(models, ensure_ascii=False)
    for expected in ("acestep-v15-xl-turbo", "acestep-v15-xl-sft"):
        if expected not in serialized:
            raise SystemExit(f"model missing from /v1/models: {expected}")
    print("models: OK")

    if not args.generate:
        return

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    project = request_json(
        "POST",
        f"{base}/api/projects",
        {"name": f"smoke-{stamp}"},
    )
    job = request_json(
        "POST",
        f"{base}/api/projects/{project['id']}/generate",
        {
            "profile": "draft",
            "prompt": "short instrumental test, live drums, electric bass, clean guitar",
            "lyrics": "",
            "vocal_language": "ja",
            "duration": 10,
            "bpm": 100,
            "key_scale": "C Major",
            "time_signature": "4",
            "batch_size": 1,
            "use_random_seed": False,
            "seed": 12345,
            "reference_strength": 0.2,
            "audio_format": "wav",
        },
        timeout=60,
    )
    print(f"generation job: {job['id']}")

    deadline = time.monotonic() + 3600
    while time.monotonic() < deadline:
        current = request_json("GET", f"{base}/api/jobs/{job['id']}")
        print(
            f"\r{current['status']:>9} {current['progress'] * 100:5.1f}% "
            f"{current['message'][:70]:70}",
            end="",
            flush=True,
        )
        if current["status"] == "succeeded":
            print("\nsmoke generation: OK")
            bootstrap = request_json(
                "GET",
                f"{base}/api/bootstrap?project_id={project['id']}",
            )
            if not bootstrap.get("candidates"):
                raise SystemExit("generation succeeded but no candidate was stored")
            print(f"candidate: {bootstrap['candidates'][0]['id']}")
            return
        if current["status"] == "failed":
            print()
            raise SystemExit(f"generation failed: {current['message']}")
        time.sleep(2)

    raise SystemExit("generation smoke test timed out")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
