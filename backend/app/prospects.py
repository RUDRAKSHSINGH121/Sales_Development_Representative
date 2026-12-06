"""Lead sources: Hunter.io domain search, Apollo.io people search, and bulk/CSV import."""
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User, Lead
from .schemas import LeadCreate
from .security import current_user

router = APIRouter(tags=["Find Leads"])

HUNTER = "https://api.hunter.io/v2"
APOLLO = "https://api.apollo.io/api/v1"


def _key(name: str) -> str:
    value = (getattr(settings, name) or "").strip().strip('"')
    if not value:
        env = name.upper()
        raise HTTPException(status_code=400, detail=f"{env} is not set. Run setup_lead_sources.bat (or add {env} to backend/.env) and restart.")
    return value


def _api_error(provider: str, resp: httpx.Response) -> HTTPException:
    try:
        data = resp.json()
        msg = (
            (data.get("errors") or [{}])[0].get("details")
            if isinstance(data.get("errors"), list)
            else data.get("error") or data.get("message")
        ) or resp.text[:300]
    except Exception:
        msg = resp.text[:300]
    hint = ""
    if resp.status_code in (401, 403):
        hint = " Check that the API key is correct and that your plan allows this endpoint."
    if resp.status_code == 429:
        hint = " You've hit the provider's free-plan limit; try again later."
    return HTTPException(status_code=502, detail=f"{provider} error ({resp.status_code}): {msg}.{hint}")


@router.get("/prospects/status")
def status(user: User = Depends(current_user)):
    return {
        "hunter": bool((settings.hunter_api_key or "").strip()),
        "apollo": bool((settings.apollo_api_key or "").strip()),
    }


@router.get("/prospects/hunter")
def hunter_search(
    domain: str = Query(..., min_length=3, description="Company domain, e.g. stripe.com"),
    limit: int = Query(10, ge=1, le=100),
    user: User = Depends(current_user),
):
    key = _key("hunter_api_key")
    domain = domain.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
    try:
        r = httpx.get(f"{HUNTER}/domain-search", params={"domain": domain, "limit": limit, "api_key": key}, timeout=30)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Could not reach Hunter.io: {e}")
    if r.status_code != 200:
        raise _api_error("Hunter.io", r)
    data = r.json().get("data") or {}
    company = data.get("organization") or domain
    location = ", ".join(x for x in [data.get("city"), data.get("country")] if x) or None
    results = []
    for e in data.get("emails") or []:
        if not e.get("value"):
            continue
        results.append({
            "first_name": e.get("first_name") or "",
            "last_name": e.get("last_name") or "",
            "email": e.get("value"),
            "job_title": e.get("position"),
            "company": company,
            "industry": data.get("industry"),
            "company_size": data.get("headcount"),
            "website": domain,
            "location": location,
            "linkedin_url": e.get("linkedin"),
            "confidence": e.get("confidence"),
            "source": "Hunter.io",
        })
    return {"company": company, "domain": domain, "results": results}


@router.get("/prospects/hunter/email")
def hunter_email_finder(
    domain: str = Query(..., min_length=3),
    first_name: str = Query(..., min_length=1),
    last_name: str = Query(..., min_length=1),
    user: User = Depends(current_user),
):
    key = _key("hunter_api_key")
    try:
        r = httpx.get(
            f"{HUNTER}/email-finder",
            params={"domain": domain, "first_name": first_name, "last_name": last_name, "api_key": key},
            timeout=30,
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Could not reach Hunter.io: {e}")
    if r.status_code != 200:
        raise _api_error("Hunter.io", r)
    data = r.json().get("data") or {}
    if not data.get("email"):
        raise HTTPException(status_code=404, detail="Hunter.io couldn't find an email for this person.")
    return {"email": data["email"], "confidence": data.get("score")}


class ApolloSearchIn(BaseModel):
    titles: list[str] = []
    locations: list[str] = []
    domains: list[str] = []
    keywords: str | None = None
    page: int = 1
    per_page: int = 25


@router.post("/prospects/apollo")
def apollo_search(payload: ApolloSearchIn, user: User = Depends(current_user)):
    key = _key("apollo_api_key")
    body: dict = {"page": max(1, payload.page), "per_page": max(1, min(100, payload.per_page))}
    if payload.titles:
        body["person_titles"] = [t.strip() for t in payload.titles if t.strip()]
        body["include_similar_titles"] = True
    if payload.locations:
        body["person_locations"] = [l.strip() for l in payload.locations if l.strip()]
    if payload.domains:
        body["q_organization_domains_list"] = [d.strip().lower() for d in payload.domains if d.strip()]
    if payload.keywords and payload.keywords.strip():
        body["q_keywords"] = payload.keywords.strip()
    try:
        r = httpx.post(
            f"{APOLLO}/mixed_people/api_search",
            json=body,
            headers={"x-api-key": key, "Content-Type": "application/json", "Cache-Control": "no-cache"},
            timeout=30,
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Could not reach Apollo.io: {e}")
    if r.status_code != 200:
        raise _api_error("Apollo.io", r)
    data = r.json()
    results = []
    for p in data.get("people") or []:
        org = p.get("organization") or {}
        website = (org.get("website_url") or org.get("primary_domain") or "").replace("https://", "").replace("http://", "").strip("/") or None
        email = p.get("email")
        if email and ("not_unlocked" in email or "domain.com" in email):
            email = None
        results.append({
            "first_name": p.get("first_name") or "",
            "last_name": p.get("last_name") or p.get("last_name_obfuscated") or "",
            "email": email,
            "job_title": p.get("title"),
            "company": org.get("name") or "",
            "industry": org.get("industry"),
            "company_size": str(org.get("estimated_num_employees")) if org.get("estimated_num_employees") else None,
            "website": website,
            "location": ", ".join(x for x in [p.get("city"), p.get("state"), p.get("country")] if x) or None,
            "linkedin_url": p.get("linkedin_url"),
            "source": "Apollo.io",
        })
    total = (data.get("pagination") or {}).get("total_entries") or data.get("total_entries")
    return {"results": results, "total": total, "page": body["page"]}


class BulkLeadIn(BaseModel):
    first_name: str = ""
    last_name: str = ""
    email: str = ""
    company: str = ""
    job_title: str | None = None
    industry: str | None = None
    company_size: str | None = None
    website: str | None = None
    location: str | None = None
    notes: str | None = None
    linkedin_url: str | None = None
    source: str | None = None
    annual_revenue: str | None = None
    quarterly_revenue: str | None = None
    market_share: str | None = None


class BulkImportIn(BaseModel):
    leads: list[BulkLeadIn]


@router.post("/leads/bulk")
def bulk_import(payload: BulkImportIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Import many leads at once (used by CSV import and the Find Leads page). Skips duplicates and invalid rows."""
    existing = {e.lower() for e in db.scalars(select(Lead.email).where(Lead.owner_id == user.id)).all()}
    created, skipped = 0, []
    for i, row in enumerate(payload.leads, start=1):
        email = (row.email or "").strip().lower()
        label = f"Row {i} ({email or (row.first_name + ' ' + row.last_name).strip() or 'blank'})"
        if email and email in existing:
            skipped.append(f"{label}: already in your leads")
            continue
        notes = [n for n in [row.notes, f"LinkedIn: {row.linkedin_url}" if row.linkedin_url else None,
                             f"Source: {row.source}" if row.source else None] if n]
        try:
            data = LeadCreate(
                first_name=(row.first_name or "").strip() or "Unknown",
                last_name=(row.last_name or "").strip() or "-",
                email=email,
                company=(row.company or "").strip() or (email.split("@")[-1] if "@" in email else "Unknown"),
                job_title=(row.job_title or None),
                industry=(row.industry or None),
                company_size=(str(row.company_size) if row.company_size else None),
                website=(row.website or None),
                location=(row.location or None),
                notes="\n".join(notes) or None,
                annual_revenue=(row.annual_revenue or None),
                quarterly_revenue=(row.quarterly_revenue or None),
                market_share=(row.market_share or None),
            )
        except ValidationError:
            skipped.append(f"{label}: missing or invalid email")
            continue
        db.add(Lead(**data.model_dump(), owner_id=user.id))
        existing.add(email)
        created += 1
    db.commit()
    return {"created": created, "skipped": len(skipped), "details": skipped[:50]}
