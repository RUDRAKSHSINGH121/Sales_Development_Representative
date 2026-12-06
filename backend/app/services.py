import json
from openai import OpenAI
from google import genai
from .config import settings
from .models import Lead

OPENAI_MODELS = [
    "gpt-4o-mini",
    "gpt-4o",
    "gpt-3.5-turbo",
]

GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-3.6-flash",
    "gemini-2.0-flash",
    "gemini-2.5-pro",
]

def _clean_json(raw: str) -> dict:
    if not raw:
        return {}
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except Exception:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise

def _generate_with_openai(prompt: str) -> str:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    
    kwargs = {"api_key": settings.openai_api_key, "timeout": 25.0}
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url

    client = OpenAI(**kwargs)
    last_err = None
    for model_name in OPENAI_MODELS:
        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert B2B SDR AI. Always respond in strict, valid JSON format only.",
                    },
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
            )
            content = response.choices[0].message.content
            if content:
                return content
        except Exception as e:
            last_err = e
            continue
    raise last_err or RuntimeError("OpenAI content generation failed")

def _generate_with_gemini(prompt: str) -> str:
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    client = genai.Client(api_key=settings.gemini_api_key)
    last_err = None
    for model_name in GEMINI_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            if response.text:
                return response.text
        except Exception as e:
            last_err = e
            continue
    raise last_err or RuntimeError("Gemini content generation failed")

def _generate_any(prompt: str, primary: str) -> str | None:
    """Try the primary AI provider, then the other one. Returns None if both fail."""
    order = [_generate_with_openai, _generate_with_gemini]
    if primary == "gemini":
        order.reverse()
    for fn in order:
        try:
            return fn(prompt)
        except Exception as e:
            print(f"[AI] {fn.__name__} failed: {str(e)[:300]}")
    return None


SENIOR_TITLES = ("ceo", "cto", "cfo", "coo", "cmo", "founder", "owner", "president", "vp", "vice president",
                 "head", "director", "chief", "partner", "principal")
MID_TITLES = ("manager", "lead", "senior")


_MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9,
         "t": 1e12, "trillion": 1e12, "l": 1e5, "lakh": 1e5, "lac": 1e5, "cr": 1e7, "crore": 1e7}


def parse_money(value) -> float | None:
    """'$12.5M' -> 12500000, '85 Cr' -> 850000000, '1,200,000' -> 1200000."""
    import re
    if value is None:
        return None
    text = str(value).lower().replace(",", "").strip()
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*([a-z]+)?", text)
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "").strip()
    return num * _MULT.get(unit, 1)


def _fmt_money(v: float) -> str:
    for size, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= size:
            return f"{v / size:.1f}{suf}"
    return f"{v:.0f}"


def _fmt_like(value: float, sample: str) -> str:
    """Format a total in the same currency symbol and unit the user typed (e.g. '₹ 128.0 Cr')."""
    import re
    sample = sample.strip()
    m = re.match(r"^([^\d\-.]*)\s*-?[\d,.]+\s*([A-Za-z]+)?", sample)
    if not m:
        return _fmt_money(value)
    symbol, unit = (m.group(1) or "").strip(), (m.group(2) or "")
    mult = _MULT.get(unit.lower())
    if mult:
        return f"{symbol}{value / mult:,.1f} {unit}".strip()
    return f"{symbol}{_fmt_money(value)}"


def financial_signals(lead) -> tuple[int, list[str]]:
    """Score adjustment and human-readable signals from revenue, 6-quarter trend and market share."""
    adj, signals = 0, []
    rev = parse_money(getattr(lead, "annual_revenue", None))
    if rev:
        if rev >= 100e6: adj += 10
        elif rev >= 10e6: adj += 7
        elif rev >= 1e6: adj += 4
        signals.append(f"Annual revenue: {lead.annual_revenue}")

    raw_q = getattr(lead, "quarterly_revenue", None) or ""
    quarters = [q for q in (parse_money(x) for x in str(raw_q).split(",")) if q is not None]
    if len(quarters) >= 2:
        total = sum(quarters)
        first = sum(quarters[: max(1, len(quarters) // 2)]) / max(1, len(quarters) // 2)
        last = sum(quarters[-max(1, len(quarters) // 2):]) / max(1, len(quarters) // 2)
        growth = ((last - first) / first * 100) if first else 0
        if growth >= 15: adj += 10
        elif growth >= 3: adj += 5
        elif growth <= -10: adj -= 10
        elif growth < 0: adj -= 4
        trend = "growing" if growth > 2 else "declining" if growth < -2 else "flat"
        signals.append(f"Last {len(quarters)} quarters: {_fmt_like(total, str(raw_q).split(',')[0])} total, {trend} ({growth:+.0f}%)")

    share_raw = getattr(lead, "market_share", None)
    share = parse_money(share_raw)
    if share is not None:
        if share >= 20: adj += 10
        elif share >= 5: adj += 6
        elif share > 0: adj += 2
        signals.append(f"Market share: {share_raw}")
    return adj, signals


def _offline_qualify(lead: Lead) -> dict:
    """Rule-based fallback used when no AI provider is reachable."""
    score, signals = 20, []
    title = (lead.job_title or "").lower()
    if any(t in title for t in SENIOR_TITLES):
        score += 25; signals.append(f"Decision-maker title: {lead.job_title}")
    elif any(t in title for t in MID_TITLES):
        score += 12; signals.append(f"Mid-level title: {lead.job_title}")
    size = str(lead.company_size or "")
    digits = "".join(ch if ch.isdigit() else " " for ch in size).split()
    if digits:
        n = int(digits[-1])
        if n >= 50:
            score += 15; signals.append(f"Company size: {size}")
        elif n >= 10:
            score += 8; signals.append(f"Company size: {size}")
    if lead.industry:
        score += 5; signals.append(f"Industry: {lead.industry}")
    if lead.website:
        score += 5; signals.append("Company website on file")
    if lead.notes:
        score += 5
    fin_adj, fin_signals = financial_signals(lead)
    score += fin_adj
    signals = fin_signals + signals
    score = max(0, min(100, score))
    status = "qualified" if score >= 70 else "review" if score >= 45 else "unqualified"
    return {
        "score": score,
        "status": status,
        "reasoning": "[Offline rules - AI provider unavailable] Scored from job title seniority, company size, revenue, 6-quarter revenue trend, market share and profile completeness.",
        "signals": (signals or [f"Company: {lead.company}"])[:6],
    }


def _offline_email(lead: Lead, purpose: str, tone: str, context: str | None) -> dict:
    """Template fallback used when no AI provider is reachable."""
    first = lead.first_name or "there"
    company = lead.company or "your team"
    role = f" as {lead.job_title}" if lead.job_title else ""
    industry = f" in {lead.industry}" if lead.industry else ""
    extra = f"\n\n{context.strip()}" if context and context.strip() else ""
    body = (
        f"Hi {first},\n\n"
        f"I came across {company}{industry} and wanted to reach out to you{role}. "
        f"I'm getting in touch regarding {purpose.lower() if purpose else 'a possible fit between our teams'}."
        f"{extra}\n\n"
        f"Would you be open to a quick 15-minute call next week to see if this is relevant for {company}?\n\n"
        f"Best regards"
    )
    return {"subject": f"{company} x quick idea"[:255], "body": body}


def lead_context(lead: Lead) -> str:
    return json.dumps(
        {
            "name": f"{lead.first_name} {lead.last_name}",
            "company": lead.company,
            "role": lead.job_title,
            "industry": lead.industry,
            "company_size": lead.company_size,
            "website": lead.website,
            "notes": lead.notes,
            "annual_revenue": getattr(lead, "annual_revenue", None),
            "revenue_last_6_quarters_oldest_to_newest": getattr(lead, "quarterly_revenue", None),
            "market_share": getattr(lead, "market_share", None),
        },
        default=str,
    )

def qualify(lead: Lead) -> dict:
    """
    Objective 4: OpenAI-based Lead Qualification.
    Evaluates B2B lead fit using only supplied facts and returns structured scoring, status, reasoning, and key signals.
    """
    prompt = (
        f"Evaluate this B2B lead for sales qualification using only supplied facts. "
        f"Return JSON strictly with the following keys:\n"
        f"- 'score': integer between 0 and 100 representing ICP fit\n"
        f"- 'status': one of 'qualified', 'review', or 'unqualified'\n"
        f"- 'reasoning': concise 1-2 sentence explanation of the score\n"
        f"- 'signals': array of 2-4 factual qualification signal strings observed from the lead data\n\n"
        f"Weigh these factors: seniority/decision power of the contact, company size, company annual revenue, "
        f"the revenue trend across the last 6 quarters (growth is positive, decline is negative), and the company's market share. "
        f"When financial data is present, mention revenue scale, quarterly trend and market share in the reasoning and signals. "
        f"If a field is missing, do not guess it.\n"
        f"Do not invent facts. Lead Profile:\n{lead_context(lead)}"
    )
    raw_text = _generate_any(prompt, primary="gemini")
    if raw_text is None:
        return _offline_qualify(lead)
    data = _clean_json(raw_text)
    score = max(0, min(100, int(data.get("score", 50))))
    status = str(data.get("status", "review")).lower()
    if status not in {"qualified", "review", "unqualified"}:
        status = "review"

    raw_signals = data.get("signals", [])
    signals = []
    if isinstance(raw_signals, dict):
        for k, v in raw_signals.items():
            val_str = ", ".join(str(x) for x in v) if isinstance(v, list) else str(v)
            signals.append(f"{k.replace('_', ' ').title()}: {val_str}")
    elif isinstance(raw_signals, list):
        for s in raw_signals:
            if isinstance(s, dict):
                signals.append(": ".join(str(x) for x in s.values()))
            else:
                signals.append(str(s))
    else:
        signals = [str(raw_signals)]

    if not signals:
        signals = [f"Company: {lead.company}", f"Role: {lead.job_title or 'Contact'}"]

    return {
        "score": score,
        "status": status,
        "reasoning": str(data.get("reasoning", "Evaluated based on provided company and profile data.")),
        "signals": signals[:6],
    }

def generate_email(lead: Lead, purpose: str, tone: str, context: str | None) -> dict:
    """
    Objective 5: Gemini-based Personalized Email Generation.
    Generates tailored B2B outreach drafts using supplied lead information and Google Gemini.
    """
    prompt = (
        f'Write a highly personalized, compelling B2B sales email as strict JSON: {{"subject": string, "body": string}}.\n'
        f"Use only these lead facts and optional SDR context; do not fabricate claims or company achievements.\n"
        f"Target Lead: {lead_context(lead)}\n"
        f"Email Purpose: {purpose}\n"
        f"Tone: {tone}\n"
        f"Additional SDR Context: {context or 'None'}\n\n"
        f"Ensure the email has a captivating subject line and a concise, high-converting body with a clear call to action."
    )
    raw_text = _generate_any(prompt, primary="gemini")
    if raw_text is None:
        return _offline_email(lead, purpose, tone, context)
    data = _clean_json(raw_text)
    return {
        "subject": str(data.get("subject", "Introduction"))[:255],
        "body": str(data.get("body", "")),
    }
