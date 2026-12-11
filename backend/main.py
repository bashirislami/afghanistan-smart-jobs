import os, re, sqlite3, hashlib, time, smtplib, ssl, json
from email.message import EmailMessage
from contextlib import closing
from datetime import date, datetime, timezone
from typing import Optional
from urllib.parse import urljoin

import httpx
import psycopg
from psycopg.rows import dict_row
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = 'postgresql://' + DATABASE_URL[len('postgres://'):]
DB_PATH = os.getenv('DATABASE_PATH', os.path.join(APP_DIR, 'smart_jobs.db'))
ADMIN_TOKEN = os.getenv('ADMIN_TOKEN', '')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
OPENAI_BASE_URL = os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
ALLOWED_ORIGINS = [x.strip() for x in os.getenv('ALLOWED_ORIGINS', '*').split(',') if x.strip()]

app = FastAPI(title='Afghanistan Smart Jobs API', version='1.0.0')
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS if ALLOWED_ORIGINS != ['*'] else ['*'], allow_credentials=False, allow_methods=['*'], allow_headers=['*'])

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    profile: dict = Field(default_factory=dict)

class ManualJob(BaseModel):
    title: str
    organization: str
    province: str = ''
    category: str = 'Other'
    education: str = ''
    experience: str = ''
    deadline: Optional[str] = None
    salary: str = ''
    apply_email: str = ''
    apply_url: str = ''
    source_url: str = ''
    description: str = ''


class DatabaseConnection:
    """Small adapter so the existing parameterized SQL works with SQLite and PostgreSQL."""
    def __init__(self, connection, postgres=False):
        self.connection = connection
        self.postgres = postgres

    def execute(self, query, params=()):
        if self.postgres:
            query = query.replace('?', '%s')
        return self.connection.execute(query, params)

    def commit(self):
        return self.connection.commit()

    def close(self):
        return self.connection.close()


def db():
    if DATABASE_URL:
        conn = psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=10)
        return DatabaseConnection(conn, postgres=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return DatabaseConnection(conn)


def init_db():
    with closing(db()) as c:
        id_definition = 'BIGSERIAL PRIMARY KEY' if DATABASE_URL else 'INTEGER PRIMARY KEY AUTOINCREMENT'
        c.execute(f'''CREATE TABLE IF NOT EXISTS jobs (
            id {id_definition}, fingerprint TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL, organization TEXT NOT NULL, province TEXT, category TEXT,
            education TEXT, experience TEXT, deadline TEXT, salary TEXT,
            apply_email TEXT, apply_url TEXT, source_name TEXT, source_url TEXT,
            description TEXT, published_at TEXT, fetched_at TEXT, status TEXT DEFAULT 'open',
            raw_text TEXT
        )''')
        c.execute('CREATE INDEX IF NOT EXISTS idx_jobs_deadline ON jobs(deadline)')
        c.execute('CREATE INDEX IF NOT EXISTS idx_jobs_title ON jobs(title)')
        c.commit()

@app.on_event('startup')
def startup():
    init_db()


def admin_guard(authorization: Optional[str] = Header(default=None)):
    if not ADMIN_TOKEN:
        raise HTTPException(503, 'ADMIN_TOKEN در تنظیمات سرور تعیین نشده است.')
    if authorization != f'Bearer {ADMIN_TOKEN}':
        raise HTTPException(401, 'دسترسی مدیر معتبر نیست.')


def normalize(s: str) -> str:
    return re.sub(r'\s+', ' ', (s or '').replace('\xa0', ' ')).strip()

PROVINCES = {
 'kabul':'Kabul','daykundi':'Daykundi','daikundi':'Daykundi','nuristan':'Nuristan','herat':'Herat','farah':'Farah','balkh':'Balkh','mazar':'Balkh','kandahar':'Kandahar','nangarhar':'Nangarhar','badakhshan':'Badakhshan','bamyan':'Bamyan','parwan':'Parwan','khost':'Khost','kunduz':'Kunduz','takhar':'Takhar','ghazni':'Ghazni','helmand':'Helmand','faryab':'Faryab','jawzjan':'Jowzjan','jowzjan':'Jowzjan','badghis':'Badghis','baghlan':'Baghlan','samangan':'Samangan','panjshir':'Panjshir','kapisa':'Kapisa','laghman':'Laghman','logar':'Logar','wardak':'Wardak','maidan wardak':'Wardak','paktea':'Paktia','paktia':'Paktia','paktika':'Paktika','kunar':'Kunar','nimroz':'Nimroz','ghor':'Ghor','uruzgan':'Uruzgan','zabul':'Zabul','sar-e pol':'Sar-e Pol'
}

def infer_category(text: str) -> str:
    t = (text or '').lower()
    groups = [
      ('Health', ['nurse','doctor','midwife','vaccinator','medical','health','clinic','پزشک','پرستار','قابله','صحت']),
      ('Education', ['teacher','education','school','trainer','تعلیم','آموزش','معلم']),
      ('Finance', ['finance','account','bookkeeper','financial','حسابدار','مالی']),
      ('IT', ['it officer','software','developer','database','information technology','برنامه نویس','کمپیوتر']),
      ('HR', ['human resources','hr officer','recruitment','منابع انسانی']),
      ('Procurement', ['procurement','purchasing','تدارکات']),
      ('Logistics', ['logistics','supply chain','warehouse','لوجستیک']),
      ('Engineering', ['engineer','engineering','construction','انجنیری']),
      ('Field', ['field officer','project officer','project coordinator','monitoring','ساحوی','پروژه']),
      ('Admin', ['admin','administrative','office assistant','دفتری','اداری']),
      ('Communication', ['communication','media','public relations','رسانه']),
    ]
    for cat, words in groups:
        if any(w in t for w in words): return cat
    return 'Other'


def first_match(patterns, text):
    for p in patterns:
        m = re.search(p, text, re.I | re.S)
        if m: return normalize(m.group(1))
    return ''


def parse_acbar_detail(url: str, list_context: str = '') -> dict:
    headers = {'User-Agent':'Mozilla/5.0 (compatible; AfghanistanSmartJobs/1.0; +https://example.org/bot)'}
    r = httpx.get(url, headers=headers, timeout=25, follow_redirects=True)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, 'html.parser')
    text = normalize(soup.get_text(' ', strip=True))
    h1 = soup.find('h1')
    title = normalize(h1.get_text(' ', strip=True)) if h1 else ''
    if not title: title = normalize(soup.title.get_text()) if soup.title else 'Untitled vacancy'

    org = ''
    if h1:
        for node in h1.find_all_next(['h2','h3','p','div'], limit=8):
            candidate = normalize(node.get_text(' ', strip=True))
            if candidate and candidate.lower() not in {'open','quick summary'} and len(candidate) < 150:
                org = candidate; break
    if not org: org = 'Organization not stated'

    location = first_match([r'Location\s+(.+?)\s+Category', r'Location\s+(.+?)\s+Published'], text)
    province = ''
    for key, value in PROVINCES.items():
        if key in (location or '').lower(): province = value; break
    category_raw = first_match([r'Category\s+(.+?)\s+Published'], text)
    category = infer_category(title + ' ' + category_raw) if category_raw else infer_category(title + ' ' + text[:2500])
    education = first_match([r'Education\s+(.+?)\s+Experience', r'### Education\s+(.+?)\s+### Experience'], text)
    experience = first_match([r'Experience\s+(.+?)(?:About the Company|Job Summary|Job Requirements|Submission Guideline|Salary|Contract Duration)'], text)
    salary = first_match([r'Salary\s+(.+?)\s+Contract Duration'], text)
    published = first_match([r'Published\s+(\d{4}-\d{2}-\d{2})'], text)
    deadline = first_match([r'(?:Closing Date|Deadline|Application Deadline)\s*:?\s*(\d{4}-\d{2}-\d{2})'], text)
    if not deadline:
        deadline = first_match([r'(\d{4}-\d{2}-\d{2})'], list_context)

    submission_text = ''
    for heading in soup.find_all(['h2','h3','h4']):
        if 'submission guideline' in normalize(heading.get_text(' ', strip=True)).lower():
            parts=[]
            for node in heading.find_all_next(['p','li','div','a'], limit=35):
                label=normalize(node.get_text(' ', strip=True))
                if label: parts.append(label)
                if len(' '.join(parts)) > 5000: break
            submission_text=' '.join(parts)
            break
    if not submission_text:
        marker=re.search(r'Email / Application', text, re.I)
        if marker: submission_text=text[marker.start():marker.start()+3500]
    emails = list(dict.fromkeys(re.findall(r'[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}', submission_text, re.I)))
    apply_email = emails[0] if emails else ''
    apply_url = ''
    for a in soup.find_all('a', href=True):
        href = a['href'].strip()
        label = normalize(a.get_text(' ', strip=True)).lower()
        if href.startswith('mailto:') and submission_text and (href[7:].split('?')[0].lower() in submission_text.lower()):
            apply_email = href[7:].split('?')[0]
        elif href.startswith('http') and ('apply' in label or 'form' in label or 'application' in label or 'microsoft.com' in href or 'forms.' in href):
            apply_url = href; break
    if not apply_url:
        for a in soup.find_all('a', href=True):
            href = a['href'].strip()
            if href.startswith('http') and 'acbar.org' not in href and ('forms.' in href or 'apply' in href.lower()):
                apply_url = href; break

    description = ''
    for heading in soup.find_all(['h2','h3','h4']):
        label = normalize(heading.get_text(' ', strip=True)).lower()
        if label in {'job summary','job requirements','submission guideline'}:
            bits=[]
            for sib in heading.find_all_next(['p','li','div'], limit=28):
                val=normalize(sib.get_text(' ',strip=True))
                if val and val.lower() not in {'job summary','job requirements','submission guideline'}: bits.append(val)
                if len(' '.join(bits)) > 2200: break
            description += '\n'.join(bits) + '\n'
    description = normalize(description)[:4500] or text[:1800]
    fp = hashlib.sha256((title.lower()+'|'+org.lower()+'|'+url.split('?')[0]).encode()).hexdigest()
    return dict(fingerprint=fp,title=title,organization=org,province=province,category=category,education=education,experience=experience,deadline=deadline or None,salary=salary,apply_email=apply_email,apply_url=apply_url,source_name='ACBAR',source_url=url,description=description,published_at=published or None,raw_text=text[:12000])


def scrape_acbar(max_pages=3, max_details=60):
    base='https://www.acbar.org/en/jobs'
    headers={'User-Agent':'Mozilla/5.0 (compatible; AfghanistanSmartJobs/1.0)'}
    found=[]; seen=set()
    for page in range(max_pages):
        url=base if page==0 else f'{base}?page={page}'
        response=httpx.get(url,headers=headers,timeout=25,follow_redirects=True)
        response.raise_for_status()
        soup=BeautifulSoup(response.text,'html.parser')
        for a in soup.find_all('a',href=True):
            href=urljoin(base,a['href'])
            if '/en/jobs/details/' not in href or href in seen: continue
            seen.add(href)
            parent=a; context=normalize(a.get_text(' ',strip=True))
            for _ in range(7):
                if not parent.parent: break
                parent=parent.parent
                candidate=normalize(parent.get_text(' ',strip=True))
                if len(candidate) <= 1200 and normalize(a.get_text(' ',strip=True)).lower() in candidate.lower():
                    context=candidate
                    if re.search(r'\d{4}-\d{2}-\d{2}',candidate): break
            found.append((href,context))
        if len(found)>=max_details: break
    jobs=[]
    for url,context in found[:max_details]:
        try:
            jobs.append(parse_acbar_detail(url,context))
            time.sleep(0.25)
        except Exception as e:
            print('ACBAR detail skipped',url,str(e)[:180])
    return jobs


def upsert_jobs(items):
    now=datetime.now(timezone.utc).isoformat()
    inserted=updated=0
    with closing(db()) as c:
        for j in items:
            cols=['fingerprint','title','organization','province','category','education','experience','deadline','salary','apply_email','apply_url','source_name','source_url','description','published_at','fetched_at','raw_text']
            vals=[j.get(k,'') for k in cols]
            cur=c.execute('SELECT id FROM jobs WHERE fingerprint=?',(j['fingerprint'],)).fetchone()
            if cur:
                c.execute('''UPDATE jobs SET title=?,organization=?,province=?,category=?,education=?,experience=?,deadline=?,salary=?,apply_email=?,apply_url=?,source_name=?,source_url=?,description=?,published_at=?,fetched_at=?,raw_text=?,status=CASE WHEN ? IS NOT NULL AND ? < CAST(CURRENT_DATE AS TEXT) THEN 'closed' ELSE 'open' END WHERE fingerprint=?''',
                  [j.get('title'),j.get('organization'),j.get('province'),j.get('category'),j.get('education'),j.get('experience'),j.get('deadline'),j.get('salary'),j.get('apply_email'),j.get('apply_url'),j.get('source_name'),j.get('source_url'),j.get('description'),j.get('published_at'),now,j.get('raw_text'),j.get('deadline'),j.get('deadline'),j['fingerprint']])
                updated+=1
            else:
                c.execute('''INSERT INTO jobs (fingerprint,title,organization,province,category,education,experience,deadline,salary,apply_email,apply_url,source_name,source_url,description,published_at,fetched_at,raw_text,status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(fingerprint) DO NOTHING''', vals[:15]+[now,vals[16], 'closed' if j.get('deadline') and j['deadline'] < date.today().isoformat() else 'open'])
                inserted+=1
        c.execute("UPDATE jobs SET status='closed' WHERE deadline IS NOT NULL AND deadline < date('now')")
        c.commit()
    return inserted,updated


def row_to_dict(row):
    d=dict(row)
    d['isExternal']=True
    d['isOpen']=d.get('status')!='closed'
    d['req']='؛ '.join(x for x in [d.get('education'),d.get('experience')] if x)
    d['org']=d.get('organization')
    d['applyEmail']=d.get('apply_email')
    d['sourceUrl']=d.get('source_url')
    d['deadline']=d.get('deadline') or ''
    return d

@app.get('/api/health')
def health():
    with closing(db()) as c:
        count=c.execute('SELECT COUNT(*) AS count FROM jobs').fetchone()['count']
    return {'ok':True,'service':'Afghanistan Smart Jobs API','jobs':count,'ai_configured':bool(OPENAI_API_KEY),'time':datetime.now(timezone.utc).isoformat()}

@app.get('/api/jobs')
def get_jobs(q: str='', province: str='', category: str='', open_only: bool=False, limit: int=300):
    sql='SELECT * FROM jobs WHERE 1=1'; args=[]
    if q:
        sql += ' AND (title LIKE ? OR organization LIKE ? OR description LIKE ? OR education LIKE ? OR experience LIKE ?)'
        args += [f'%{q}%']*5
    if province: sql+=' AND province=?'; args.append(province)
    if category: sql+=' AND category=?'; args.append(category)
    if open_only: sql+=" AND status='open' AND (deadline IS NULL OR deadline >= date('now'))"
    sql+=' ORDER BY COALESCE(deadline,\'9999-12-31\') ASC, fetched_at DESC LIMIT ?'; args.append(min(max(limit,1),500))
    with closing(db()) as c: rows=c.execute(sql,args).fetchall()
    return {'count':len(rows),'jobs':[row_to_dict(r) for r in rows]}

@app.post('/api/admin/sync/acbar', dependencies=[Depends(admin_guard)])
def sync_acbar(max_pages: int=3, max_details: int=60):
    try:
        items=scrape_acbar(max_pages=min(max(max_pages,1),10),max_details=min(max(max_details,1),150))
        ins,upd=upsert_jobs(items)
        return {'ok':True,'source':'ACBAR','fetched':len(items),'inserted':ins,'updated':upd,'message':'همگام‌سازی انجام شد؛ بست‌های بدون تاریخ ختم به‌عنوان تاریخ نامشخص نگهداری می‌شوند.'}
    except httpx.HTTPError as e:
        raise HTTPException(502,f'دریافت اطلاعات از ACBAR ناموفق بود: {str(e)[:250]}')

@app.post('/api/admin/jobs', dependencies=[Depends(admin_guard)])
def add_manual_job(job: ManualJob):
    url=job.source_url or f'manual:{job.title}:{job.organization}'
    fp=hashlib.sha256((job.title.lower()+'|'+job.organization.lower()+'|'+url).encode()).hexdigest()
    item=job.model_dump(); item.update(fingerprint=fp,source_name='Manual',source_url=url,raw_text=job.description)
    upsert_jobs([item])
    return {'ok':True,'message':'آگهی ثبت شد.'}

@app.post('/api/chat')
async def chat(req: ChatRequest):
    message=normalize(req.message)
    terms=[t for t in re.split(r'\s+',message) if len(t)>2]
    with closing(db()) as c:
        rows=c.execute("SELECT * FROM jobs WHERE status='open' AND (deadline IS NULL OR deadline>=date('now')) ORDER BY fetched_at DESC LIMIT 300").fetchall()
    candidates=[]
    for row in rows:
        d=row_to_dict(row); hay=' '.join([d.get('title',''),d.get('organization',''),d.get('province',''),d.get('category',''),d.get('education',''),d.get('experience',''),d.get('description','')]).lower()
        score=sum(1 for term in terms if term.lower() in hay)
        if score: candidates.append((score,d))
    candidates.sort(key=lambda x:x[0],reverse=True)
    matches=[x[1] for x in candidates[:12]]
    profile=json.dumps(req.profile,ensure_ascii=False) if req.profile else '{}'
    if OPENAI_API_KEY:
        system=('تو دستیار هوشمند کاریابی افغانستان هستی. فقط بر اساس داده‌های بست ارائه‌شده پاسخ بده. '
                'اگر تاریخ ختم، شرایط، تجربه یا ایمیل در داده‌ها موجود نیست، صریح بگو «در منبع مشخص نشده» و هرگز حدس نزن. '
                'بست منقضی‌شده را پیشنهاد نکن. در مورد ایمیل/لینک درخواست، فقط مقدار واقعی موجود را بیان کن. پاسخ را به دری روان و خلاصه بده. '
                'برای تناسب رزومه، کمبودهای شرایط را شفاف توضیح بده.')
        payload={'model':OPENAI_MODEL,'temperature':0.2,'messages':[{'role':'system','content':system},{'role':'user','content':f'پروفایل کارجو: {profile}\nبست‌های مرتبط (JSON): {json.dumps(matches,ensure_ascii=False)}\nدرخواست کارجو: {message}'}]}
        try:
            async with httpx.AsyncClient(timeout=45) as client:
                resp=await client.post(f'{OPENAI_BASE_URL}/chat/completions',headers={'Authorization':f'Bearer {OPENAI_API_KEY}'},json=payload)
                resp.raise_for_status(); answer=resp.json()['choices'][0]['message']['content']
            return {'reply':answer,'jobs':matches,'ai':True}
        except Exception as e:
            return {'reply':'اتصال هوش مصنوعی موقتاً ناکام شد؛ نتایج جستجوی موجود را نمایش می‌دهم.','jobs':matches,'ai':False,'warning':str(e)[:180]}
    answer=(f'در بانک اطلاعاتی فعلی {len(matches)} بست مرتبط پیدا شد. ' if matches else 'در بانک اطلاعاتی فعلی بست منطبق پیدا نشد. ')
    answer+='هوش مصنوعی هنوز با کلید API فعال نشده؛ نتایج زیر بر اساس جستجوی اطلاعات ثبت‌شده است.'
    return {'reply':answer,'jobs':matches,'ai':False,'needs_api_key':True}

@app.post('/api/admin/recheck-expired', dependencies=[Depends(admin_guard)])
def recheck_expired():
    with closing(db()) as c:
        cur=c.execute("UPDATE jobs SET status='closed' WHERE deadline IS NOT NULL AND deadline < date('now')")
        c.commit()
        return {'ok':True,'closed':cur.rowcount}
