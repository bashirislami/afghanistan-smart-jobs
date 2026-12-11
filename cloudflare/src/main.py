import hashlib
import json
import re
from datetime import datetime, timezone, date
from typing import Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from workers import asgi

app = FastAPI(title="Afghanistan Smart Jobs API", version="1.1.0-cloudflare")


def env_of(request: Request):
    return request.scope["env"]


def setting(env, key: str, default: str = "") -> str:
    value = getattr(env, key, default)
    return str(value or default)


def d1(env):
    return env.DB


def as_python(value):
    converter = getattr(value, "to_py", None)
    return converter() if callable(converter) else value


async def rows(stmt):
    result = as_python(await stmt.all())
    if isinstance(result, dict):
        return [as_python(item) for item in result.get("results", [])]
    return [as_python(item) for item in getattr(result, "results", [])]


async def first(stmt):
    return as_python(await stmt.first())


async def run(stmt):
    return as_python(await stmt.run())


def row_dict(row):
    item = dict(as_python(row))
    item["isExternal"] = True
    item["isOpen"] = item.get("status") != "closed"
    item["req"] = "؛ ".join(x for x in (item.get("education"), item.get("experience")) if x)
    item["org"] = item.get("organization")
    item["applyEmail"] = item.get("apply_email")
    item["sourceUrl"] = item.get("source_url")
    item["deadline"] = item.get("deadline") or ""
    return item


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    profile: dict = Field(default_factory=dict)


class ManualJob(BaseModel):
    title: str
    organization: str
    province: str = ""
    category: str = "Other"
    education: str = ""
    experience: str = ""
    deadline: Optional[str] = None
    salary: str = ""
    apply_email: str = ""
    apply_url: str = ""
    source_url: str = ""
    description: str = ""


async def admin_guard(request: Request, authorization: Optional[str] = Header(default=None)):
    env = env_of(request)
    token = setting(env, "ADMIN_TOKEN")
    if not token:
        raise HTTPException(503, "ADMIN_TOKEN در تنظیمات Cloudflare تعیین نشده است.")
    if authorization != f"Bearer {token}":
        raise HTTPException(401, "دسترسی مدیر معتبر نیست.")


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").replace("\xa0", " ")).strip()


def infer_category(text: str) -> str:
    t = text.lower()
    groups = {
        "Health": ["nurse", "doctor", "midwife", "vaccinator", "medical", "health", "clinic", "پرستار", "صحت"],
        "Education": ["teacher", "education", "school", "تعلیم", "آموزش", "معلم"],
        "Finance": ["finance", "account", "financial", "حسابدار", "مالی"],
        "IT": ["software", "developer", "database", "information technology", "برنامه نویس"],
        "HR": ["human resources", "hr officer", "recruitment", "منابع انسانی"],
        "Procurement": ["procurement", "purchasing", "تدارکات"],
        "Logistics": ["logistics", "supply chain", "warehouse", "لوجستیک"],
        "Engineering": ["engineer", "engineering", "construction", "انجنیری"],
    }
    for category, terms in groups.items():
        if any(term in t for term in terms):
            return category
    return "Other"


def extract(patterns, text):
    for pattern in patterns:
        match = re.search(pattern, text, re.I | re.S)
        if match:
            return normalize(match.group(1))
    return ""


def parse_job(url: str, html: str, context: str = "") -> dict:
    soup = BeautifulSoup(html, "html.parser")
    text = normalize(soup.get_text(" ", strip=True))
    h1 = soup.find("h1")
    title = normalize(h1.get_text(" ", strip=True)) if h1 else (normalize(soup.title.get_text()) if soup.title else "Untitled vacancy")
    organization = "Organization not stated"
    if h1:
        for node in h1.find_all_next(["h2", "h3", "p", "div"], limit=8):
            candidate = normalize(node.get_text(" ", strip=True))
            if candidate and len(candidate) < 150 and candidate.lower() not in {"open", "quick summary"}:
                organization = candidate
                break
    location = extract([r"Location\s+(.+?)\s+Category", r"Location\s+(.+?)\s+Published"], text)
    provinces = ["Kabul", "Daykundi", "Daikundi", "Herat", "Balkh", "Kandahar", "Nangarhar", "Badakhshan", "Bamyan", "Ghazni", "Helmand", "Faryab", "Kunduz", "Takhar", "Ghor"]
    province = next((("Daykundi" if p.lower() == "daikundi" else p) for p in provinces if p.lower() in location.lower()), "")
    deadline = extract([r"(?:Closing Date|Deadline|Application Deadline)\s*:?\s*(\d{4}-\d{2}-\d{2})", r"(\d{4}-\d{2}-\d{2})"], context)
    published = extract([r"Published\s+(\d{4}-\d{2}-\d{2})"], text)
    education = extract([r"Education\s+(.+?)\s+Experience"], text)
    experience = extract([r"Experience\s+(.+?)(?:About the Company|Job Summary|Job Requirements|Submission Guideline|Salary)"], text)
    salary = extract([r"Salary\s+(.+?)\s+Contract Duration"], text)
    emails = re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.I)
    apply_url = ""
    for link in soup.find_all("a", href=True):
        href = urljoin(url, link["href"].strip())
        label = normalize(link.get_text(" ", strip=True)).lower()
        if href.startswith("http") and ("apply" in label or "application" in label or "forms." in href or "microsoft.com" in href):
            apply_url = href
            break
    description = text[:3500]
    fingerprint = hashlib.sha256((title.lower() + "|" + organization.lower() + "|" + url.split("?")[0]).encode()).hexdigest()
    return {
        "fingerprint": fingerprint, "title": title, "organization": organization,
        "province": province, "category": infer_category(title + " " + text[:2500]),
        "education": education, "experience": experience, "deadline": deadline or None,
        "salary": salary, "apply_email": emails[0] if emails else "", "apply_url": apply_url,
        "source_name": "ACBAR", "source_url": url, "description": description,
        "published_at": published or None, "raw_text": text[:12000],
    }


async def save_jobs(env, items):
    dbx = d1(env)
    now = datetime.now(timezone.utc).isoformat()
    inserted = updated = 0
    for job in items:
        existing = await first(dbx.prepare("SELECT id FROM jobs WHERE fingerprint = ?").bind(job["fingerprint"]))
        values = [
            job.get("title", ""), job.get("organization", ""), job.get("province", ""),
            job.get("category", "Other"), job.get("education", ""), job.get("experience", ""),
            job.get("deadline"), job.get("salary", ""), job.get("apply_email", ""),
            job.get("apply_url", ""), job.get("source_name", "Manual"), job.get("source_url", ""),
            job.get("description", ""), job.get("published_at"), now, job.get("raw_text", ""),
            "closed" if job.get("deadline") and job["deadline"] < date.today().isoformat() else "open",
            job["fingerprint"],
        ]
        if existing:
            sql = """UPDATE jobs SET title=?,organization=?,province=?,category=?,education=?,experience=?,deadline=?,salary=?,apply_email=?,apply_url=?,source_name=?,source_url=?,description=?,published_at=?,fetched_at=?,raw_text=?,status=?,fingerprint=? WHERE fingerprint=?"""
            await run(dbx.prepare(sql).bind(*values, job["fingerprint"]))
            updated += 1
        else:
            sql = """INSERT INTO jobs (title,organization,province,category,education,experience,deadline,salary,apply_email,apply_url,source_name,source_url,description,published_at,fetched_at,raw_text,status,fingerprint) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(fingerprint) DO NOTHING"""
            result = await run(dbx.prepare(sql).bind(*values))
            meta = result.get("meta", {}) if isinstance(result, dict) else {}
            inserted += int(meta.get("changes", 0) > 0)
    await run(dbx.prepare("UPDATE jobs SET status='closed' WHERE deadline IS NOT NULL AND deadline < date('now')"))
    return inserted, updated


async def scrape_acbar(max_pages: int, max_details: int):
    base = "https://www.acbar.org/en/jobs"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; AfghanistanSmartJobs/1.1)"}
    found = {}
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=headers) as client:
        for page in range(max_pages):
            url = base if page == 0 else f"{base}?page={page}"
            response = await client.get(url)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            for anchor in soup.find_all("a", href=True):
                href = urljoin(base, anchor["href"])
                if "/en/jobs/details/" in href and href not in found:
                    parent = anchor
                    context = normalize(anchor.get_text(" ", strip=True))
                    for _ in range(6):
                        if not parent.parent:
                            break
                        parent = parent.parent
                        candidate = normalize(parent.get_text(" ", strip=True))
                        if len(candidate) < 1200 and normalize(anchor.get_text(" ", strip=True)).lower() in candidate.lower():
                            context = candidate
                            if re.search(r"\d{4}-\d{2}-\d{2}", candidate):
                                break
                    found[href] = context
            if len(found) >= max_details:
                break
        jobs = []
        for url, context in list(found.items())[:max_details]:
            try:
                detail = await client.get(url)
                detail.raise_for_status()
                jobs.append(parse_job(url, detail.text, context))
            except Exception:
                continue
    return jobs


@app.get("/api/health")
async def health(request: Request):
    env = env_of(request)
    result = await first(d1(env).prepare("SELECT COUNT(*) AS count FROM jobs"))
    count = result["count"] if result else 0
    return {"ok": True, "service": "Afghanistan Smart Jobs API", "jobs": count,
            "ai_configured": bool(setting(env, "OPENAI_API_KEY")),
            "time": datetime.now(timezone.utc).isoformat()}


@app.get("/api/jobs")
async def get_jobs(request: Request, q: str = "", province: str = "", category: str = "", open_only: bool = False, limit: int = 300):
    env = env_of(request)
    sql = "SELECT * FROM jobs WHERE 1=1"
    args = []
    if q:
        sql += " AND (title LIKE ? OR organization LIKE ? OR description LIKE ? OR education LIKE ? OR experience LIKE ?)"
        args.extend([f"%{q}%"] * 5)
    if province:
        sql += " AND province=?"
        args.append(province)
    if category:
        sql += " AND category=?"
        args.append(category)
    if open_only:
        sql += " AND status='open' AND (deadline IS NULL OR deadline >= date('now'))"
    sql += " ORDER BY COALESCE(deadline,'9999-12-31') ASC, fetched_at DESC LIMIT ?"
    args.append(min(max(limit, 1), 500))
    result = await rows(d1(env).prepare(sql).bind(*args))
    jobs = [row_dict(item) for item in result]
    return {"count": len(jobs), "jobs": jobs}


@app.post("/api/admin/sync/acbar", dependencies=[Depends(admin_guard)])
async def sync_acbar(request: Request, max_pages: int = 2, max_details: int = 10):
    pages = min(max(max_pages, 1), 2)
    details = min(max(max_details, 1), 3)
    try:
        items = await scrape_acbar(pages, details)
        inserted, updated = await save_jobs(env_of(request), items)
        return {"ok": True, "source": "ACBAR", "fetched": len(items), "inserted": inserted,
                "updated": updated, "message": "همگام‌سازی مرحله‌ای انجام شد؛ برای هر اجرا حداکثر ۳ جزئیات دریافت می‌شود."}
    except Exception as exc:
        raise HTTPException(502, f"دریافت اطلاعات از ACBAR ناموفق بود: {str(exc)[:180]}")


@app.post("/api/admin/jobs", dependencies=[Depends(admin_guard)])
async def add_manual_job(job: ManualJob, request: Request):
    url = job.source_url or f"manual:{job.title}:{job.organization}"
    fingerprint = hashlib.sha256((job.title.lower() + "|" + job.organization.lower() + "|" + url).encode()).hexdigest()
    item = job.model_dump()
    item.update(fingerprint=fingerprint, source_name="Manual", source_url=url, raw_text=job.description)
    await save_jobs(env_of(request), [item])
    return {"ok": True, "message": "آگهی ثبت شد."}


@app.post("/api/admin/recheck-expired", dependencies=[Depends(admin_guard)])
async def recheck_expired(request: Request):
    result = await run(d1(env_of(request)).prepare("UPDATE jobs SET status='closed' WHERE deadline IS NOT NULL AND deadline < date('now')"))
    meta = result.get("meta", {}) if isinstance(result, dict) else {}
    return {"ok": True, "closed": meta.get("changes", 0)}


@app.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    env = env_of(request)
    message = normalize(req.message)
    terms = [term for term in re.split(r"\s+", message) if len(term) > 2]
    data = await rows(d1(env).prepare("SELECT * FROM jobs WHERE status='open' AND (deadline IS NULL OR deadline>=date('now')) ORDER BY fetched_at DESC LIMIT 300"))
    candidates = []
    for row in data:
        item = row_dict(row)
        haystack = " ".join(str(item.get(k) or "") for k in ("title", "organization", "province", "category", "education", "experience", "description")).lower()
        score = sum(term.lower() in haystack for term in terms)
        if score:
            candidates.append((score, item))
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    matches = [item for _, item in candidates[:12]]
    api_key = setting(env, "OPENAI_API_KEY")
    if api_key:
        base = setting(env, "OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = setting(env, "OPENAI_MODEL", "gpt-4o-mini")
        system = ("تو دستیار هوشمند کاریابی افغانستان هستی. فقط بر اساس داده‌های بست پاسخ بده. "
                  "اطلاعات ناموجود را حدس نزن؛ بست منقضی را پیشنهاد نکن. پاسخ را به دری روان بده.")
        payload = {"model": model, "temperature": 0.2, "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": f"پروفایل کارجو: {json.dumps(req.profile, ensure_ascii=False)}\nبست‌ها: {json.dumps(matches, ensure_ascii=False)}\nدرخواست: {message}"},
        ]}
        try:
            async with httpx.AsyncClient(timeout=25) as client:
                response = await client.post(base + "/chat/completions", headers={"Authorization": f"Bearer {api_key}"}, json=payload)
                response.raise_for_status()
                answer = response.json()["choices"][0]["message"]["content"]
            return {"reply": answer, "jobs": matches, "ai": True}
        except Exception:
            return {"reply": "اتصال هوش مصنوعی موقتاً ناکام شد؛ نتایج جستجوی موجود را نمایش می‌دهم.", "jobs": matches, "ai": False}
    reply = (f"در بانک اطلاعاتی فعلی {len(matches)} بست مرتبط پیدا شد. " if matches else "در بانک اطلاعاتی فعلی بست منطبق پیدا نشد. ")
    reply += "هوش مصنوعی مولد هنوز با کلید API فعال نشده؛ نتایج بر اساس جستجوی بانک اطلاعاتی است."
    return {"reply": reply, "jobs": matches, "ai": False, "needs_api_key": True}


Default = asgi.entrypoint(app)


@app.api_route("/{path:path}", methods=["GET", "HEAD"])
async def serve_frontend(path: str, request: Request):
    """Serve the frontend through the Workers Static Assets binding."""
    env = env_of(request)
    asset_path = path or "index.html"
    response = await env.ASSETS.fetch(f"https://assets.local/{asset_path}")
    body = await response.bytes()
    return Response(content=body, status_code=response.status, headers=response.headers)
