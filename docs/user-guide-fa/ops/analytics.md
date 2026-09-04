# اسکنرِ آنومالی — Analytics (`/analytics`)

[← فهرست](../README.md) · گروه ناوبری: **Ops**

## این صفحه برای چیست؟

همان جدولِ [Markets](../markets/markets.md)، از قبل مرتب‌شده بر اساسِ زیرامتیازِ `anomaly` — «Use Markets for saved-style filters» (متنِ صفحه).

## منبع داده و تازگی

- API: `GET /api/v1/markets/rankings?by=anomaly&limit=50` — یک‌بار در لود، بدونِ Poll.

## فرمولِ anomaly

`anomaly_score = ۰٫۵×امتیازِ نوسان + ۰٫۳×امتیازِ پایداری + ۰٫۲×(۱۰۰ اگر «غیرعادی» باشد وگرنه ۰)` — «غیرعادی» یعنی صدکِ رنج≥۹۵، یا امتیازِ نوسان≥۸۵، یا حرکتِ پیاپیِ ≥۶ کندل. (`app/analytics/engine.py:578-579`)

## ⚠️ نکته: ستونِ Signal همیشه خالی است

`RankTable` ستونی به نامِ Signal دارد که انتظار می‌رود `signalStrength` را نشان دهد. اما تابعِ `intel_to_dict` (که پاسخِ همین endpoint را می‌سازد) هرگز این فیلد را پر نمی‌کند — `signalStrength` فقط در endpointِ جداگانه‌ی `/trading/scanner` پر می‌شود. یعنی در صفحه‌ی Analytics این ستون همیشه «—» است؛ این یک فیلدِ واقعاً پرنشده است، نه یک محدودیتِ داده‌ای موقت.

## صفحاتِ مرتبط

- **[Markets](../markets/markets.md)** — همان داده با فیلترِ کامل‌تر.
- **[Scanner](../markets/scanner.md)** — همان جدول، ولی با ستونِ Signalِ واقعاً پرشده.
