# واچ‌لیست‌ها — Watchlists (`/watchlists`)

[← فهرست](../README.md) · گروه ناوبری: **Ops**

## این صفحه برای چیست؟

مدیریتِ لیست‌های شخصیِ نماد، به‌همراهِ امتیازِ Activity (چند تایم‌فریم) و امتیازِ خبری برایِ هرکدام.

## منبع داده و تازگی

- API: `GET /api/v1/watchlists`، `GET /api/v1/trading/activity/matrix?symbols=...`، `GET /api/v1/news/watchlist` — بدونِ Poll، فقط با تغییرِ لیست دوباره فچ می‌شود.
- نمادهایِ ۱دقیقه‌ای فقط برایِ همین واچ‌لیست‌ها ingest می‌شوند (نه کلِ بازار) — طبقِ سندِ [Activity](../tape/activity.md).

## جدولِ متریک‌ها

| فیلد | معنی | ارجاع کد |
|---|---|---|
| **activityScore** (per TF) | همان فرمولِ [Activity](../tape/activity.md) — مستقیم از `STORE.activity` خوانده می‌شود. | `app/trading/activity/engine.py::matrix_for` |
| **newsScore** | ⚠️ اولین خبرِ منطبق با نماد (نه لزوماً جدیدترین یا مهم‌ترین) — ترتیب بر اساسِ زمانِ پردازش است، نه صدکِ اهمیت. | `apps/api/app/api/news.py::watchlist_news` |

## صفحاتِ مرتبط

- **[Activity](../tape/activity.md)** — منبعِ کاملِ فرمولِ activityScore.
- **[News](../tape/news.md)** — منبعِ کاملِ فرمولِ impactScore.
