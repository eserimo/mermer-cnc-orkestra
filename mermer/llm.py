"""Claude API erişimi. Kimlik bilgisi yoksa None döner; sistem kural tabanlı yedekle çalışır."""
from __future__ import annotations
import json, os

MODEL = os.environ.get("MERMER_MODEL", "claude-opus-5-5")


def istemci():
    try:
        import anthropic
    except ImportError:
        return None
    try:
        c = anthropic.Anthropic()
        # kimlik bilgisi yoksa ilk çağrıda AuthenticationError verir; burada sadece nesneyi kuruyoruz
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.path.isdir(os.path.expanduser("~/.config/anthropic"))):
            return None
        return c
    except Exception:
        return None


def json_iste(sistem: str, kullanici: list | str, sema: dict, effort="medium") -> dict | None:
    """Şemaya uygun JSON döndürür; erişim yoksa / ret olursa None."""
    import anthropic
    c = istemci()
    if c is None:
        return None
    try:
        r = c.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=sistem,
            messages=[{"role": "user", "content": kullanici}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": sema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        return None
    except anthropic.RateLimitError:
        return None
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude API hatası {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError:
        return None
    if r.stop_reason in ("refusal", "max_tokens"):
        return None
    metin = "".join(b.text for b in r.content if b.type == "text")
    return json.loads(metin)
