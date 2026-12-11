# استقرار کاریاب هوشمند افغانستان روی Cloudflare

این مسیر جایگزین Render و Railway است. رابط سایت و API روی یک Worker و یک دامنه اجرا می‌شوند و داده‌ها در Cloudflare D1 ذخیره می‌شوند. پروژه Alpha B مستقل است و در این مخزن تغییری نمی‌کند.

## معماری

- Python Worker با FastAPI و ASGI
- Cloudflare D1 با binding به نام `DB`
- رابط فعلی از پوشه `frontend/` به‌صورت Static Assets
- کلیدها فقط به‌صورت Secret در Cloudflare
- هم‌دامنه بودن API و سایت؛ در نتیجه نیازی به تنظیم CORS جداگانه نیست

## پیش‌نیازهای حساب

یک حساب رایگان Cloudflare کافی است. کارت بانکی برای شروع پلن Free لازم نیست. پیش از Deploy باید یک D1 Database ساخته شود و شناسه آن در `cloudflare/wrangler.jsonc` قرار گیرد.

## ساخت D1

در Cloudflare Dashboard:
1. وارد Storage & Databases → D1 SQL Database شو.
2. Create database را انتخاب کن.
3. نام را `afghanistan-smart-jobs` بگذار.
4. شناسه Database ID را کپی کن.
5. در فایل `cloudflare/wrangler.jsonc` به‌جای `REPLACE_WITH_D1_DATABASE_ID` قرار بده.

## ساخت Worker

در پوشه `cloudflare/`:
1. ابزارهای Cloudflare Python Workers را با مستندات رسمی نصب کن.
2. وابستگی‌ها را با uv نصب کن.
3. Migration دیتابیس را روی D1 اجرا کن.
4. Secretهای `ADMIN_TOKEN` و در صورت داشتن، `OPENAI_API_KEY` را با Wrangler ثبت کن.
5. Deploy را اجرا کن.

نمونه فرمان‌ها (در ترمینال، از داخل پوشه cloudflare):

```bash
uv sync
uv run pywrangler d1 migrations apply afghanistan-smart-jobs --remote
uv run pywrangler secret put ADMIN_TOKEN
uv run pywrangler secret put OPENAI_API_KEY
uv run pywrangler deploy
```

اگر کلید هوش مصنوعی نداری، مرحله ثبت `OPENAI_API_KEY` را رد کن؛ جستجوی بانک اطلاعاتی همچنان کار می‌کند.

## APIهای نگه‌داشته‌شده

- `GET /api/health`
- `GET /api/jobs`
- `POST /api/admin/sync/acbar`
- `POST /api/admin/jobs`
- `POST /api/admin/recheck-expired`
- `POST /api/chat`

رمز مدیر باید در درخواست‌های مدیریتی به شکل `Authorization: Bearer <ADMIN_TOKEN>` ارسال شود.

## محدودیت آگاهانه مرحله اول

همگام‌سازی ACBAR در هر درخواست حداکثر ۲ صفحه فهرست و ۱۰ صفحه جزئیات را می‌خواند تا یک اجرای Worker طولانی و پرهزینه نشود. برای جمع‌آوری کامل‌تر، باید همگام‌سازی به صف/Workflow و چند مرحله تقسیم شود. این نسخه هنوز تست فشار ۱۰۰ کاربر هم‌زمان یا تست زنده در حساب Cloudflare کاربر را نگذرانده است.

## امنیت

- هرگز `ADMIN_TOKEN` یا `OPENAI_API_KEY` را در GitHub، HTML یا پیام چت قرار نده.
- شناسه D1 محرمانه مانند رمز نیست، اما باید شناسه واقعی حساب خودت باشد.
- پیش از ذخیره رزومه و اطلاعات شخصی، سیاست حریم خصوصی و سازوکار حذف حساب باید تکمیل شود.
- پس از Deploy، مسیر `/api/health` و ثبت/خواندن یک آگهی آزمایشی را بررسی کن.


## آزمایش محلی پیش از Deploy

در محیطی که Python 3.13، Node.js و uv نصب است:

```bash
cd cloudflare
uv sync
uv run pywrangler dev
```

سپس در مرورگر مسیر `http://localhost:8787/api/health` را باز کن. برای آزمایش D1 محلی، ابتدا migration را روی دیتابیس محلی اجرا کن:

```bash
uv run pywrangler d1 migrations apply afghanistan-smart-jobs --local
```

این آزمایش محلی نیاز به توکن Cloudflare ندارد. انتشار عمومی اما نیازمند ورود به حساب Cloudflare و تنظیم شناسه واقعی D1 و Secrets است.
