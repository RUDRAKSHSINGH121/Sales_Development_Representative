"""Diagnose Gemini / OpenAI keys. Run from the backend folder."""
import traceback
from app.config import settings
from google import genai

key = settings.gemini_api_key or ""
print("GEMINI key prefix:", key[:6], "len", len(key))
for label, kwargs in [("AI Studio", {"api_key": key}), ("Vertex express", {"api_key": key, "vertexai": True})]:
    try:
        client = genai.Client(**kwargs)
    except Exception as e:
        print(f"[{label}] client error: {e!r}")
        continue
    for m in ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.0-flash", "gemini-3.6-flash"]:
        try:
            r = client.models.generate_content(model=m, contents="Reply with the word OK")
            print(f"[{label}] {m}: OK -> {(r.text or '').strip()[:40]}")
        except Exception as e:
            print(f"[{label}] {m}: FAIL -> {str(e)[:300]}")

print("\nOPENAI base:", settings.openai_base_url)
try:
    from openai import OpenAI
    c = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url or None, timeout=25)
    r = c.chat.completions.create(model="gpt-4o-mini", messages=[{"role": "user", "content": "Reply OK"}])
    print("[OpenAI] gpt-4o-mini: OK ->", r.choices[0].message.content)
except Exception as e:
    print("[OpenAI] FAIL ->", str(e)[:300])
