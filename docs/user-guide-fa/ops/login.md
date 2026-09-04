# نشستِ ورود — Session / Login (`/login`)

[← فهرست](../README.md) · گروه ناوبری: **Ops** (با نامِ «Session»)

## این صفحه برای چیست؟

فرمِ ورود به داشبورد — «Ourbit keys never enter this form» (متنِ صفحه، تأییدشده در کد: این فرم فقط `username`/`password`ِ خودِ داشبورد را می‌گیرد، نه کلیدهایِ صرافی).

## چطور کار می‌کند

`POST /v1/auth/login` — مقایسه‌ی سادهٔ رشته‌ای با `DASHBOARD_USERNAME`/`DASHBOARD_PASSWORD` (تنظیماتِ سرور)، بدونِ هش/سالت در همین مقایسه؛ محدودیتِ نرخِ ۱۰ درخواست/دقیقه. موفقیت → کوکیِ JWTِ httpOnly.

این یک صفحه‌ی واقعاً ساده است — هیچ محاسبه‌ی تحلیلی/معاملاتی ندارد.

## صفحاتِ مرتبط

- **[Account/Positions](../trader/positions.md)** — `/account` عیناً همان کامپوننتِ `/positions` است (نه یک صفحه‌ی جدا).
