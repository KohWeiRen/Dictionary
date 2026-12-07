"""Structured AI calls for the Spanish tutor.

The tutor is provider-agnostic. OpenCode Go (OpenAI-compatible) is the default;
plain OpenAI-compatible endpoints and the legacy Gemini Interactions API are
supported. Every response is validated locally before it reaches Telegram.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import uuid
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from Custom_modules.errors import AIUnavailable
from Custom_modules.learning_store import reserve_request

OPENCODE_ENDPOINT = "https://opencode.ai/inference/go/openai/v1/chat/completions"
OPENCODE_DEFAULT_MODEL = "deepseek-v4.1-flash"
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_DEFAULT_MODEL = "gemini-3.8-flash"
GEMINI_FREE_TIER_MODELS = ("gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash")
MAX_MODEL_ATTEMPTS = 3
Result = TypeVar("Result", bound=BaseModel)
logger = logging.getLogger(__name__)


class _AttemptFailure(AIUnavailable):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


def _key(name: str) -> str:
    return os.getenv(name, "").strip()


def _openai_key(provider: str) -> str:
    if provider == "opencode":
        return _key("OPENCODE_API_KEY") or _key("AI_API_KEY")
    return _key("AI_API_KEY") or _key("OPENAI_API_KEY")


def _gemini_key() -> str:
    return _key("GEMINI_API_KEY")


def _explicit_provider() -> str | None:
    value = _key("AI_PROVIDER").lower()
    if value in ("", "auto"):
        return None
    if value not in ("opencode", "openai", "gemini"):
        raise AIUnavailable("AI_PROVIDER must be opencode, openai or gemini.")
    return value


def provider_name(provider: str | None = None) -> str:
    if provider:
        if provider not in ("opencode", "openai", "gemini"):
            raise AIUnavailable("Unknown AI provider.")
        return provider
    explicit = _explicit_provider()
    if explicit:
        return explicit
    if _openai_key("opencode"):
        return "opencode"
    if _gemini_key():
        return "gemini"
    return "opencode"


def provider_label(provider: str | None = None) -> str:
    return {"opencode": "OpenCode Go", "openai": "OpenAI-compatible AI", "gemini": "Gemini"}[provider_name(provider)]


def _openai_endpoint(provider: str) -> str:
    if provider == "opencode":
        return (_key("AI_BASE_URL") or "https://opencode.ai/inference/go/openai/v1").rstrip("/") + "/chat/completions"
    return (_key("AI_BASE_URL") or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"


def model_sequence(provider: str | None = None) -> tuple[str, ...]:
    chosen = provider_name(provider)
    if chosen == "gemini":
        primary = _key("GEMINI_MODEL") or GEMINI_DEFAULT_MODEL
        configured = _key("GEMINI_FALLBACK_MODELS")
        if configured.lower() == "none":
            return (primary,)
        fallbacks = [item.strip() for item in configured.split(",") if item.strip()] if configured else list(GEMINI_FREE_TIER_MODELS)
        if any(model not in GEMINI_FREE_TIER_MODELS for model in fallbacks):
            raise AIUnavailable("GEMINI_FALLBACK_MODELS must contain verified free-tier models: " + ", ".join(GEMINI_FREE_TIER_MODELS) + "; or use 'none'.")
        return tuple(dict.fromkeys([primary, *fallbacks]))[:MAX_MODEL_ATTEMPTS]
    primary = _key("AI_MODEL") or (OPENCODE_DEFAULT_MODEL if chosen == "opencode" else "")
    if not primary:
        raise AIUnavailable("Set AI_MODEL for the OpenAI-compatible provider.")
    configured = _key("AI_FALLBACK_MODELS")
    if configured.lower() == "none":
        fallbacks = []
    else:
        fallbacks = [item.strip() for item in configured.split(",") if item.strip()]
    return tuple(dict.fromkeys([primary, *fallbacks]))[:MAX_MODEL_ATTEMPTS]


def missing_settings(provider: str | None = None) -> list[str]:
    chosen = provider_name(provider)
    if chosen == "gemini":
        return [] if _gemini_key() else ["GEMINI_API_KEY"]
    if chosen == "opencode":
        missing = [] if _openai_key("opencode") else ["OPENCODE_API_KEY (or AI_API_KEY)"]
    else:
        missing = [] if _openai_key("openai") else ["AI_API_KEY (or OPENAI_API_KEY)"]
    if not _key("AI_MODEL") and chosen == "openai":
        missing.append("AI_MODEL")
    return missing


def _safe(value, limit=700) -> str:
    text = str(value)
    # Provider errors may echo configuration, including credentials.
    for name in ("GEMINI_API_KEY", "OPENCODE_API_KEY", "AI_API_KEY", "OPENAI_API_KEY",
                 "DATABASE_URL", "TELEGRAM_API_KEY", "WEBHOOK_SECRET"):
        secret = os.getenv(name, "")
        if secret:
            text = text.replace(secret, "[redacted]")
    text = re.sub(r"(?:sk-|AIza)[\w-]{15,}", "[redacted]", text)
    text = re.sub(r"(?:postgres(?:ql)?://|https?://)\S+", "[url redacted]", text)
    text = re.sub(r"(?i)(?:api[_ -]?key|token|password)\s*[=:]\s*[^\s,;]+", "credential=[redacted]", text)
    return " ".join(text.split())[:limit]


def _provider_schema(schema: type[BaseModel], strict: bool = False) -> dict:
    """Express length checks in descriptions; strict schemas reject some keywords."""
    def convert(value):
        if isinstance(value, list):
            return [convert(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {}
        for key, item in value.items():
            if key in ("minLength", "maxLength", "pattern", "default", "title") and strict:
                continue
            if key in ("properties", "$defs"):
                result[key] = {name: convert(child) for name, child in item.items()}
            else:
                result[key] = convert(item)
        if "maxLength" in value or "minLength" in value:
            limits = []
            if value.get("minLength"):
                limits.append(f"at least {value['minLength']}")
            if "maxLength" in value:
                limits.append(f"at most {value['maxLength']}")
            result["description"] = (result.get("description", "") + " Use " + " and ".join(limits) + " characters.").strip()
        if strict and (result.get("type") == "object" or "properties" in result):
            result["additionalProperties"] = False
            if "properties" in result:
                result["required"] = list(result["properties"])
        return result
    return convert(schema.model_json_schema())


def _schema_hint(schema: type[BaseModel]) -> str:
    return json.dumps(_provider_schema(schema, strict=False), ensure_ascii=False)


def _failure(message, category, reference, provider, model, attempt, retryable=False, **details):
    record = {"event": "ai_failure", "ref": reference, "provider": provider,
              "model": _safe(model, 100), "attempt": attempt, "category": category}
    record.update(details)
    logger.error("%s", json.dumps(record, ensure_ascii=False))
    return _AttemptFailure(f"{message} [AI: {category}; ref {reference}]", retryable)


def generate_json(system: str, prompt: str, schema: type[Result], *, session: str | None = None,
                  audio: tuple[bytes, str] | None = None, provider: str | None = None) -> Result:
    chosen = provider_name(provider)
    sequence = model_sequence(chosen)
    reference = uuid.uuid4().hex[:8]
    last = None
    for attempt, model in enumerate(sequence, start=1):
        raw = None
        try:
            raw = _request(chosen, system, prompt, schema, model, session, audio, reference, attempt, True)
            try:
                return schema.model_validate_json(raw)
            except ValidationError as error:
                fields = _validation_fields(error)
                summary = "; ".join(f"{item['field']} ({item['type']})" for item in fields[:3])
                logger.warning("%s", json.dumps({"event": "ai_repair", "ref": reference,
                                                 "provider": chosen, "model": _safe(model, 100),
                                                 "attempt": attempt, "fields": fields}, ensure_ascii=False))
                repair = ("Your previous JSON failed validation: " + summary +
                          ". Return ONLY corrected JSON matching the schema. Previous output: " +
                          (raw[:2500] if raw else ""))
                raw = _request(chosen, system, repair, schema, model, session, None, reference, attempt, False)
                try:
                    return schema.model_validate_json(raw)
                except ValidationError as second:
                    fields = _validation_fields(second)
                    summary = "; ".join(f"{item['field']} ({item['type']})" for item in fields[:3])
                    last = _failure(f"{provider_label(chosen)} returned invalid content: {summary}. Try again.",
                                    "validation", reference, chosen, model, attempt, True, fields=fields)
                    continue
        except _AttemptFailure as error:
            if not error.retryable:
                raise
            last = error
    raise AIUnavailable(f"All {len(sequence)} configured AI attempts failed. Last error: {last}") from None


def _validation_fields(error: ValidationError) -> list[dict]:
    return [{"field": _safe(".".join(str(item) for item in entry["loc"]) or "lesson", 100),
             "type": _safe(entry["type"], 80)}
            for entry in error.errors(include_input=False, include_context=False, include_url=False)[:8]]


def _request(provider: str, system: str, prompt: str, schema: type[BaseModel], model: str,
             session: str | None, audio: tuple[bytes, str] | None,
             reference: str, attempt: int, strict: bool) -> str:
    if provider == "gemini":
        return _gemini_request(system, prompt, schema, model, session, audio, reference, attempt)
    return _openai_request(provider, system, prompt, schema, model, session, audio, reference, attempt, strict)


def _user_content(prompt: str, audio: tuple[bytes, str] | None):
    if not audio:
        return prompt
    data, mime = audio
    return [{"type": "text", "text": prompt},
            {"type": "input_audio", "input_audio": {"data": base64.b64encode(data).decode("ascii"),
                                                    "format": "ogg"}}]


def _openai_request(provider, system, prompt, schema, model, session, audio, reference, attempt,
                    strict, plain=False) -> str:
    key = _openai_key(provider)
    if not key:
        raise AIUnavailable(
            "Spanish AI isn't configured yet. Set OPENCODE_API_KEY (or AI_API_KEY) on Render "
            "and in GitHub Actions secrets, then retry /lesson."
        )
    reserve_request()
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": _user_content(_with_schema(prompt, schema) if not strict else prompt, audio)},
        ],
        "temperature": 0.4,
        "max_tokens": 6000,
        "stream": False,
    }
    if strict:
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": schema.__name__.lower(), "strict": True, "schema": _provider_schema(schema, strict=True)}}
    elif not plain:
        body["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "User-Agent": "dictionary-spanish-bot/1.0"}
    if provider == "opencode":
        headers["x-opencode-session"] = hashlib.sha256((session or "dictionary-bot").encode("utf-8")).hexdigest()[:32]
    try:
        with httpx.Client(timeout=httpx.Timeout(90, connect=10)) as client:
            response = client.post(_openai_endpoint(provider), headers=headers, json=body)
    except httpx.TimeoutException as error:
        raise _failure("The Spanish tutor timed out. Try again later.", "timeout", reference,
                       provider, model, attempt, True, error_type=type(error).__name__) from None
    except httpx.HTTPError as error:
        raise _failure("The bot couldn't connect to the Spanish tutor. Try again later.", "network",
                       reference, provider, model, attempt, True, error_type=type(error).__name__) from None

    if response.is_error:
        try:
            payload = response.json()
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            error = error if isinstance(error, dict) else {}
        except ValueError:
            error = {}
        status = response.status_code
        provider_status = _safe(error.get("type") or error.get("status") or "unspecified", 80)
        reason = _safe(error.get("message") or "No provider explanation returned.")
        if status == 400 and strict:
            # Some OpenAI-compatible models accept JSON mode but not JSON Schema.
            return _openai_request(provider, system, prompt, schema, model, session, audio,
                                   reference, attempt, False)
        if status == 400 and not plain:
            # A few endpoints reject response_format entirely; the prompt still
            # carries the schema and Pydantic still validates the result.
            return _openai_request(provider, system, prompt, schema, model, session, audio,
                                   reference, attempt, False, True)
        if status == 400 and audio:
            raise _failure("This AI provider could not transcribe the voice note. Set GEMINI_API_KEY "
                           "for voice practice, or send text.", "audio", reference, provider, model,
                           attempt, False, http_status=status, provider_status=provider_status, reason=reason) from None
        if status == 429:
            raise _failure("The AI rate or quota limit was reached. Try later; saved lessons still work.",
                           "quota", reference, provider, model, attempt, False, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        if status in (401, 403):
            raise _failure("The AI provider rejected the API key or project access. Check the key.",
                           "auth", reference, provider, model, attempt, False, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        if status == 404:
            raise _failure(f"The AI provider couldn't find the configured model ({_safe(model, 100)}).",
                           "model", reference, provider, model, attempt, True, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        if status in (400, 422):
            raise _failure(f"The AI provider rejected the request. HTTP {status} / {provider_status}: {reason[:250]}",
                           "request", reference, provider, model, attempt, False, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        raise _failure(f"The AI provider returned a service error. HTTP {status} / {provider_status}: {reason[:250]}",
                       "provider", reference, provider, model, attempt, True, http_status=status,
                       provider_status=provider_status, reason=reason) from None

    try:
        result = response.json()
    except ValueError:
        raise _failure("The AI provider returned a response that wasn't valid JSON.", "response_json",
                       reference, provider, model, attempt, True, http_status=response.status_code) from None
    choices = result.get("choices") if isinstance(result, dict) else None
    if not isinstance(choices, list) or not choices:
        raise _failure("The AI provider returned an unexpected response format.", "response_shape",
                       reference, provider, model, attempt, True, http_status=response.status_code) from None
    choice = choices[0] if isinstance(choices[0], dict) else {}
    finish = choice.get("finish_reason")
    if finish == "length":
        raise _failure("The AI response was cut off. Try again.", "incomplete", reference,
                       provider, model, attempt, True, finish_reason=_safe(finish or "missing", 80)) from None
    message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
    if message.get("refusal"):
        raise _failure("The AI provider refused the request.", "refusal", reference, provider,
                       model, attempt, False, reason=_safe(message["refusal"], 250)) from None
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    if not isinstance(content, str) or not content.strip():
        raise _failure("The AI finished but returned no content.", "empty_output", reference,
                       provider, model, attempt, True) from None
    return _strip_json(content)


def _with_schema(prompt: str, schema: type[BaseModel]) -> str:
    return prompt + "\n\nReturn only one JSON object matching this schema:\n" + _schema_hint(schema)


def _strip_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _gemini_request(system, prompt, schema, model, session, audio, reference, attempt) -> str:
    key = _gemini_key()
    if not key:
        raise AIUnavailable("Gemini isn't configured. Set GEMINI_API_KEY, or use the OpenCode provider "
                            "for text practice.")
    reserve_request()
    body = {
        "model": model,
        "system_instruction": system,
        "input": prompt,
        "store": False,
        "generation_config": {"max_output_tokens": 8192},
        "response_format": {"type": "text", "mime_type": "application/json",
                            "schema": _provider_schema(schema, strict=False)},
    }
    if audio:
        data, mime = audio
        body["input"] = [{"type": "text", "text": prompt},
                         {"type": "audio", "mime_type": mime, "data": base64.b64encode(data).decode("ascii")}]
    try:
        with httpx.Client(timeout=httpx.Timeout(60, connect=10)) as client:
            response = client.post(GEMINI_ENDPOINT, headers={"x-goog-api-key": key}, json=body)
    except httpx.TimeoutException as error:
        raise _failure("Gemini timed out before returning content. Try again later.", "timeout",
                       reference, "gemini", model, attempt, True, error_type=type(error).__name__) from None
    except httpx.HTTPError as error:
        raise _failure("The bot couldn't connect to Gemini. Try again later.", "network",
                       reference, "gemini", model, attempt, True, error_type=type(error).__name__) from None

    if response.is_error:
        try:
            payload = response.json()
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            error = error if isinstance(error, dict) else {}
        except ValueError:
            error = {}
        status = response.status_code
        provider_status = _safe(error.get("status", "unspecified"), 80)
        reason = _safe(error.get("message", "No provider explanation returned."))
        if status == 429:
            raise _failure("Gemini's rate or quota limit was reached. Try later; saved lessons still work.",
                           "quota", reference, "gemini", model, attempt, False, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        if status in (401, 403):
            raise _failure("Gemini rejected the API key or project access. Check the key in AI Studio.",
                           "auth", reference, "gemini", model, attempt, False, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        if status == 404:
            raise _failure(f"Gemini couldn't find the configured model ({_safe(model, 100)}) or endpoint.",
                           "model", reference, "gemini", model, attempt, True, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        if status in (400, 422):
            raise _failure(f"Gemini rejected the request. HTTP {status} / {provider_status}: {reason[:250]}",
                           "request", reference, "gemini", model, attempt, False, http_status=status,
                           provider_status=provider_status, reason=reason) from None
        raise _failure(f"Gemini returned a service error. HTTP {status} / {provider_status}: {reason[:250]}",
                       "provider", reference, "gemini", model, attempt, True, http_status=status,
                       provider_status=provider_status, reason=reason) from None

    try:
        result = response.json()
    except ValueError:
        raise _failure("Gemini returned a response that wasn't valid JSON.", "response_json",
                       reference, "gemini", model, attempt, True, http_status=response.status_code) from None
    if not isinstance(result, dict):
        raise _failure("Gemini returned an unexpected response format.", "response_shape",
                       reference, "gemini", model, attempt, True, http_status=response.status_code) from None
    status = result.get("status")
    if status != "completed":
        safe_status = _safe(status or "missing", 80)
        raise _failure(f"Gemini didn't finish the response (status: {safe_status}). Try later.",
                       "incomplete", reference, "gemini", model, attempt, status == "incomplete",
                       interaction_status=safe_status) from None
    parts = []
    steps = result.get("steps")
    if isinstance(steps, list):
        for step in steps:
            if not isinstance(step, dict) or step.get("type") != "model_output":
                continue
            content = step.get("content")
            if isinstance(content, list):
                parts.extend(part["text"] for part in content if isinstance(part, dict)
                             and part.get("type") == "text" and isinstance(part.get("text"), str))
    if not parts and isinstance(result.get("outputs"), list):
        parts = [part["text"] for part in result["outputs"] if isinstance(part, dict)
                 and part.get("type") == "text" and isinstance(part.get("text"), str)]
    if not parts:
        raise _failure("Gemini finished but returned no content.", "empty_output", reference,
                       "gemini", model, attempt, True, interaction_status="completed") from None
    return _strip_json("".join(parts))
