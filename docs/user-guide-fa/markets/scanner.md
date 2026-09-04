# اسکنر — Scanner (`/scanner`)

[← فهرست](../README.md) · گروه ناوبری: **Markets**

## این صفحه برای چیست؟

همان جدولِ رتبه‌بندیِ [Markets](markets.md)، به‌علاوه‌یِ یک ستونِ اضافه: قدرتِ سیگنالِ فعال (در صورتِ وجود).

## منبع داده و تازگی

- API: `GET /api/v1/trading/scanner?by=...` — یک‌بار در تغییرِ فیلتر، بدونِ Poll.

## تفاوت با Markets

| فیلد | فرمول | ارجاع کد |
|---|---|---|
| **همه‌ی ستون‌های امتیازدهی** | دقیقاً همان `STORE.rankings()`ی که [Markets](markets.md) استفاده می‌کند. | `apps/api/app/api/trading.py::scanner` |
| **Signal (ستونِ اضافه)** | `confidenceScore` سیگنالِ فعال/کاندیدِ همان نماد (اگر وجود داشته باشد) — از موتورِ [Signals](../signals/signals.md)، نه از موتورِ امتیازدهیِ اصلیِ بازار. | همان‌جا |

## صفحاتِ مرتبط

- **[Markets](markets.md)** — همان داده، بدونِ ستونِ Signal.
- **[Signals](../signals/signals.md)** — منبعِ `confidenceScore`.
