# فهرستِ اهرمِ صرافی — Leverage (`/leverage`)

[← فهرست](../README.md) · گروه ناوبری: **Tape**

## این صفحه برای چیست؟

طبقه‌بندیِ کلِ نمادها بر اساسِ سقفِ اهرمِ اعلام‌شده‌ی خودِ Ourbit — «Analysis only — not a trade signal» (متنِ خودِ صفحه).

## منبع داده و تازگی

- API: `GET /api/v1/trading/leverage` — یک‌بار در لود، بدونِ Poll.
- داده از `store.contracts` می‌آید که هر ~۱۲ ساعت توسطِ workerِ ingest به‌روزرسانی می‌شود (`vol_expansion_leverage_refresh_hours=۱۲`، `apps/api/app/workers/ingest.py`) — **این یک اسنپ‌شاتِ کش‌شده است، نه لحظه‌ای**.

## جدولِ متریک‌ها

| فیلد | فرمول | ارجاع کد |
|---|---|---|
| **leverageTier** | `classify_leverage_tier(maxLeverage)` روی جدولِ آستانه: `CORE≥۷۵x، MAJOR≥۴۰x، STANDARD≥۲۰x، HIGH_RISK≥۱۰x، SPECULATIVE<۱۰x` (قابلِ تنظیم از تنظیماتِ سرور). نبودِ عدد → `UNKNOWN`. | `app/trading/vol_expansion/leverage.py::classify_leverage_tier` |
| **maxLeverage / minLeverage** | مستقیماً از پاسخِ `contract_detail` خودِ Ourbit — **دادهٔ خامِ صرافی**، محاسبه‌ی داخلی ندارد. | همان‌جا |
| **universe / تعدادِ هر Tier** | شمارشِ ساده روی `store.contracts`. | `leverage.py::leverage_universe_summary` |

## این صفحه چه چیزی را نشان نمی‌دهد

- سطحِ اهرمی که *شما* استفاده می‌کنید را نشان نمی‌دهد — این سقفِ **مجازِ صرافی** برای هر نماد است، نه اهرمِ واقعیِ هیچ پوزیشنی.

## صفحاتِ مرتبط با نامِ مشابه اما فرمولِ یکسان

- **[Vol Expansion](vol-expansion.md)** — فیلدهای `maxLeverage`/`leverageTier` را از **همین منبعِ ذخیره‌شده** می‌خواند (نه بازمحاسبه)؛ فقط اگر مقدارِ ذخیره‌شده نامعتبر باشد، خودش با همان تابعِ `classify_leverage_tier` بازمحاسبه می‌کند. یعنی برای یک نماد، عددِ این دو صفحه معمولاً **یکسان** است.
