"""Script models: OpenCode Go over HTTP, or a headless Grok CLI call."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

GO_URL = "https://opencode.ai/inference/go/openai/v1/chat/completions"
USER_AGENT = "pdf-podcast/0.1"
GROK_MODELS = ("grok-4.7", "grok-4.6", "grok-4.5")
# grok-4.7 on Go can spend several minutes reasoning before any script appears.
# The flash model returns a full episode script in well under a minute.
DEFAULT_MODEL = "opencode-go/glm-5.3-flash"

_go_models_cache: list[str] | None = None


class ProviderError(RuntimeError):
    pass


class ProviderFailure(ProviderError):
    """The provider, its login or its program failed. The message may carry raw output, so members don't see it."""


def _scrub(text: str) -> str:
    text = re.sub(r"Bearer\s+\S+", "Bearer [redacted]", text)
    text = re.sub(r"\b(?:st|rt|oc_sk)_[A-Za-z0-9_\-]+", "[redacted]", text)
    return text


def list_models() -> list[dict[str, str]]:
    models = [
        {"id": f"opencode-go/{name}", "label": f"OpenCode Go · {name}", "group": "OpenCode Go"}
        for name in go_model_ids()
    ]
    models.extend(
        {"id": f"grok-cli/{name}", "label": f"Grok CLI · {name}", "group": "Grok CLI"}
        for name in GROK_MODELS
    )
    return models


def go_model_ids() -> list[str]:
    global _go_models_cache
    if _go_models_cache is not None:
        return _go_models_cache
    try:
        out = subprocess.check_output(
            ["opencode", "models"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=45,
        )
    except (OSError, subprocess.SubprocessError):
        _go_models_cache = ["grok-4.7"]
        return _go_models_cache
    ids = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("opencode-go/"):
            ids.append(line.split("/", 1)[1])
    _go_models_cache = ids or ["grok-4.7"]
    return _go_models_cache


def complete(model_id: str, system: str, user: str, schema: dict, session_id: str) -> str:
    if model_id.startswith("opencode-go/"):
        return go_complete(model_id.split("/", 1)[1], system, user, schema, session_id)
    if model_id.startswith("grok-cli/"):
        return grok_complete(model_id.split("/", 1)[1], system, user, schema)
    raise ProviderError(f"Unknown model {model_id}.")


def _opencode_access_token() -> str:
    try:
        raw = subprocess.check_output(
            ["opencode", "auth", "export"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProviderFailure("Could not read the OpenCode login. Run opencode auth login.") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderFailure("OpenCode returned a login export that was not JSON.") from exc
    for cred in data if isinstance(data, list) else []:
        if cred.get("integrationID") != "opencode" or not cred.get("active"):
            continue
        token = (cred.get("value") or {}).get("access")
        if token:
            return token
    raise ProviderFailure("OpenCode is not signed in. Run opencode auth login.")


def _timeout() -> ProviderError:
    return ProviderError(
        "The model did not answer within 6 minutes. "
        "Try opencode-go/glm-5.3-flash, which is fast enough for a full script."
    )


def _post_go(token: str, payload: dict, session_id: str) -> tuple[int, str]:
    req = urllib.request.Request(
        GO_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-opencode-session": session_id,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=360) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        return exc.code, body
    except TimeoutError as exc:
        raise _timeout() from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise _timeout() from exc
        raise ProviderFailure(_scrub(str(exc.reason or exc))) from exc


def go_complete(model: str, system: str, user: str, schema: dict, session_id: str) -> str:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.4,
        "max_tokens": 12000,
    }
    token = _opencode_access_token()
    status, body = _post_go(token, payload, session_id)
    if status == 401:
        subprocess.run(
            ["opencode", "models"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=45,
            check=False,
        )
        token = _opencode_access_token()
        status, body = _post_go(token, payload, session_id)
    if status == 400:
        payload = {"model": model, "messages": payload["messages"]}
        status, body = _post_go(token, payload, session_id)
    if status >= 400:
        raise ProviderFailure(f"OpenCode Go returned {status}: {_scrub(body)[:500]}")
    try:
        data = json.loads(body)
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, json.JSONDecodeError, TypeError) as exc:
        raise ProviderFailure(f"OpenCode Go returned an unexpected body: {_scrub(body)[:400]}") from exc
    text = _content_text(content).strip()
    if not text:
        raise ProviderError(
            "The model spent its reply on reasoning and returned no script. "
            "Try opencode-go/glm-5.3-flash."
        )
    return text


def grok_complete(model: str, system: str, user: str, schema: dict) -> str:
    if model not in GROK_MODELS:
        raise ProviderError(f"Grok CLI model {model} is not available. Use {', '.join(GROK_MODELS)}.")
    prompt = system + "\n\n" + user
    with tempfile.TemporaryDirectory(prefix="pdf-podcast-") as tmp:
        prompt_path = Path(tmp) / "prompt.txt"
        prompt_path.write_text(prompt, encoding="utf-8")
        cmd = [
            "grok",
            "--model",
            model,
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema),
            "--max-turns",
            "2",
            "--disable-web-search",
            "--no-memory",
            "--no-subagents",
            "--permission-mode",
            "dontAsk",
            "--verbatim",
            "--prompt-file",
            str(prompt_path),
            "-p",
        ]
        env = os.environ.copy()
        try:
            proc = subprocess.run(
                cmd,
                text=True,
                capture_output=True,
                timeout=300,
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ProviderError("The Grok CLI did not finish within 5 minutes.") from exc
        except OSError as exc:
            raise ProviderFailure("The grok command is not available.") from exc
    if proc.returncode != 0:
        detail = _scrub((proc.stderr or proc.stdout or "").strip())
        raise ProviderFailure(f"Grok CLI exited {proc.returncode}: {detail[:500]}")
    return _grok_text(proc.stdout)


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                parts.append(str(part.get("text") or ""))
        return "".join(parts)
    return str(content)


def _grok_text(stdout: str) -> str:
    text = stdout.strip()
    if not text:
        raise ProviderFailure("Grok CLI returned an empty response.")
    decoder = json.JSONDecoder()
    candidates = []
    try:
        candidates.append(json.loads(text))
    except json.JSONDecodeError:
        index = text.find("{")
        while index >= 0:
            try:
                obj, end = decoder.raw_decode(text[index:])
            except json.JSONDecodeError:
                index = text.find("{", index + 1)
                continue
            candidates.append(obj)
            index = text.find("{", index + max(end, 1))
    for obj in candidates:
        found = _find_script(obj)
        if found:
            return found
    return text


def _find_script(obj) -> str:
    if isinstance(obj, str):
        return obj
    if not isinstance(obj, dict):
        return ""
    if "turns" in obj and "title" in obj:
        return json.dumps(obj)
    for key in ("structured_output", "structuredOutput"):
        if isinstance(obj.get(key), dict):
            return json.dumps(obj[key])
    for key in ("structured_output", "structuredOutput", "result", "text", "content", "message"):
        if key not in obj:
            continue
        found = _find_script(obj[key])
        if found:
            return found
    return ""
