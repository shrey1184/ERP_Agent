"""Optional LLM fallback: turns a free-text email into template fields. Off by default."""
import json
import logging

from .config import settings

log = logging.getLogger(__name__)


def _prompt(text: str, template: dict) -> str:
    spec = "\n".join(f"- {f['name']}: {f.get('hint', '')}" for f in template["fields"])
    return (
        "Extract branch details from the email below. Return ONLY a JSON object using these keys; "
        "omit any key whose value is not stated. Never guess.\n"
        f"Keys:\n{spec}\n\nEmail:\n{text}"
    )


def llm_extract(text: str, template: dict) -> dict:
    provider = settings.llm_provider
    if provider == "none" or not text.strip():
        return {}
    try:
        if provider == "groq":
            from groq import Groq

            r = Groq(api_key=settings.groq_api_key).chat.completions.create(
                model=settings.groq_model,
                messages=[{"role": "user", "content": _prompt(text, template)}],
                response_format={"type": "json_object"},
                temperature=0,
            )
            raw = r.choices[0].message.content
        elif provider == "gemini":
            from google import genai

            r = genai.Client(api_key=settings.gemini_api_key).models.generate_content(
                model=settings.gemini_model,
                contents=_prompt(text, template),
                config={"response_mime_type": "application/json", "temperature": 0},
            )
            raw = r.text
        else:
            return {}
        data = json.loads(raw)
        names = {f["name"] for f in template["fields"]}
        return {k: str(v) for k, v in data.items() if k in names and v not in (None, "")}
    except Exception:  # LLM failure must never break the pipeline
        log.exception("LLM extraction failed")
        return {}
