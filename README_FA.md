# کاریاب هوشمند افغانستان

این مخزن پروژه مستقل کاریاب هوشمند افغانستان است؛ با پروژه Alpha B ادغام نشده است.

## اجزای پروژه

- `frontend/index.html` رابط اصلی
- `frontend/integration.js` اتصال رابط به API
- `backend/` نسخه FastAPI برای اجرای محلی/سرور Python
- `cloudflare/` بسته استقرار Cloudflare Workers + FastAPI + D1
- `cloudflare/migrations/0001_init.sql` ساخت جدول بست‌ها و شاخص‌ها

## مسیر میزبانی انتخاب‌شده

**Cloudflare Workers + Python Workers (FastAPI) + D1 + Workers Static Assets.**

راهنمای استقرار: [DEPLOY_CLOUDFLARE_FA.md](DEPLOY_CLOUDFLARE_FA.md)

در این معماری رابط سایت و API از یک دامنه ارائه می‌شوند و داده‌ها در D1 ذخیره می‌شوند. فایل‌های قدیمی Render دیگر مسیر پیشنهادی این پروژه نیستند.

## APIهای موجود در نسخه Cloudflare

- `GET /api/health`
- `GET /api/jobs`
- `POST /api/admin/sync/acbar`
- `POST /api/admin/jobs`
- `POST /api/admin/recheck-expired`
- `POST /api/chat`

قرارداد پاسخ API با فیلدهای مورد استفاده رابط فعلی حفظ شده است؛ از جمله `jobs`، `count`، `reply`، `ai`، `applyEmail` و `sourceUrl`.

## نکات مهم پیش از انتشار

- شناسه واقعی D1 باید در `cloudflare/wrangler.jsonc` ثبت شود.
- `ADMIN_TOKEN` و `OPENAI_API_KEY` باید به‌عنوان Secret تنظیم شوند؛ هیچ کلیدی نباید وارد GitHub یا کد رابط شود.
- همگام‌سازی ACBAR در این نسخه محدود و مرحله‌ای است (حداکثر ۱۰ صفحه جزئیات در هر درخواست).
- تست نهایی در حساب Cloudflare و تست فشار ۱۰۰ کاربر هم‌زمان هنوز انجام نشده است.
- برای نگهداری رزومه و اطلاعات شخصی کاربران، رضایت، سیاست حریم خصوصی، حذف حساب و کنترل دسترسی باید تکمیل شود.

## اجرای نسخه قدیمی FastAPI

پوشه `backend/` برای اجرای محلی و توسعه حفظ شده است. این نسخه به‌صورت مستقیم روی Python Workers اجرا نمی‌شود؛ برای Cloudflare از بسته مستقل `cloudflare/` استفاده کنید.
