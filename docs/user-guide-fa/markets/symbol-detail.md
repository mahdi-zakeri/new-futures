# جزئیاتِ نماد — Symbol Detail (`/symbol/[symbol]`)

[← فهرست](../README.md) · گروه ناوبری: **Markets** (لینک‌شده از تقریباً همه‌جای اپ — Markets، Activity، Vol Expansion، Flow، Alerts، …)

## این صفحه برای چیست؟

نمایِ تک‌نماد از همان موتورِ اصلیِ امتیازدهیِ [Markets](markets.md) — نمودارِ قیمت، همه‌ی زیرامتیازها، دلایلِ مثبت/منفیِ امتیاز، و کتابِ سفارشِ خام.

## منبع داده و تازگی

- API: `GET /api/v1/markets/{symbol}` (همان ردیفِ intel، با همان فرمول‌هایِ سندِ [Markets](markets.md))، `GET /api/v1/markets/{symbol}/orderbook` (خام) — Poll هر ۳ ثانیه.
- هیچ فرمولِ جدیدی اینجا تعریف نمی‌شود — این صفحه صرفاً یک ردیفِ همان موتور را با جزئیاتِ کامل نشان می‌دهد.

## بخش‌ها

- **Scores**: دقیقاً همان ۸ زیرامتیازِ [Markets](markets.md).
- **Reasons (Positive/Negative)**: توضیحاتِ متنیِ خودِ موتورِ امتیازدهی برایِ اینکه چرا این عدد به این شکل درآمده.
- **Automatic answers**: پاسخ‌های آماده (question→answer) که همان موتور تولید می‌کند.
- **Order book**: پاسخِ خامِ Ourbit — بدونِ پردازش.

## صفحاتِ مرتبط

- **[Markets](markets.md)** — منبعِ کاملِ فرمولِ همه‌ی امتیازها.
- **[Vol Expansion](../tape/vol-expansion.md)**, **[Activity](../tape/activity.md)**, **[Flow](../tape/flow.md)** — هرکدام صفحه‌ی جزئیاتِ اختصاصیِ خودشان را دارند (`/vol-expansion/[symbol]`, `/flow/{symbol}`)؛ این صفحه فقط دیدِ موتورِ اصلیِ Markets است، نه آن‌ها.
