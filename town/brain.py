"""Talks to the model running in LM Studio on this Mac. Nothing leaves the computer."""
import http.client
import json
import urllib.error
import urllib.request

ADDRESS = "http://127.0.0.1:1234"
MODEL = "gov-9b"
TIMEOUT_SECONDS = 120
MAX_TOKENS = 500
TRIES = 3


class BadReply(RuntimeError):
    """The model answered, but never with something usable."""


class ModelAsleep(RuntimeError):
    """LM Studio is not running, or the model is not loaded."""


def _post(body: dict) -> dict:
    request = urllib.request.Request(f"{ADDRESS}/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        reason = error.read()[:200].decode(errors="replace")
        if error.code == 400 and "context" in reason.lower():     # asking again would never work
            raise BadReply("the question was too long for the model") from error
        raise ModelAsleep(f"LM Studio refused ({error.code}): {reason}") from error
    except (OSError, http.client.HTTPException) as error:
        raise ModelAsleep("LM Studio is not answering") from error


def ask(system: str, prompt: str, fields: dict, check=lambda reply: reply, post=_post):
    """Ask for a reply with exactly these fields. A reply that fails `check` is asked for again."""
    schema = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    problem = ""
    for _ in range(TRIES):
        note = f"\n\nYour last reply could not be used: {problem}. Try again." if problem else ""
        body = {
            "model": MODEL, "temperature": 0.8, "max_tokens": MAX_TOKENS, "reasoning_effort": "none",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt + note}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "reply", "strict": True, "schema": schema}},
        }
        try:
            choice = post(body)["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ValueError("it was too long")
            reply = json.loads(choice["message"]["content"])
            json.dumps(reply, ensure_ascii=False).encode()      # half an emoji cannot be saved: a ValueError, so ask again
            return check(reply)
        except (ValueError, KeyError, IndexError, TypeError) as error:
            problem = str(error)
    raise BadReply(f"no usable reply after {TRIES} tries: {problem}")
