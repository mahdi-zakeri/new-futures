# نمایِ کلی — Dashboard (`/dashboard`)

[← فهرست](../README.md) · گروه ناوبری: **Markets** (با نامِ «Overview»)

## این صفحه برای چیست؟

صفحه‌ی اصلیِ ورود — خلاصه‌ای از وضعیتِ کلِ بازار + سشنِ فعال + equityِ Paper، به‌همراهِ جدولِ رتبه‌بندیِ ۸۰ نمادِ برتر.

## منبع داده و تازگی

- API: `GET /api/v1/markets?limit=80`، `GET /v1/intel/summary`، `GET /api/v1/trading/overview` — Poll هر ۴ ثانیه.

## جدولِ متریک‌ها

| فیلد | فرمول | ارجاع کد |
|---|---|---|
| **Universe** | `len(STORE.tickers)` — کلِ نمادهایِ شناخته‌شده. | `app/storage/memory.py::snapshot` |
| **High volatility** | شمارشِ نمادهایی با `flags.unusualVol` (پرچمِ داخلیِ موتورِ امتیازدهی، نه صرفاً «نوسانِ بالا» به‌تنهایی). | همان‌جا |
| **Breakouts** | شمارشِ نمادهایی با تگِ `BREAKOUT`. | همان‌جا |
| **Active signals** | `len(سیگنال‌های LIVE_UI و غیرِ CANDIDATE)`. | `app/trading/pipeline.py::overview` |
| **Session** | نشست‌های فعلاً بازِ بازار (Asia/London/New York). | همان‌جا، `app/trading/sessions.py` |
| **Paper equity (simulated)** | equityِ کتابِ Paper — **حسابِ واقعی نیست** (متنِ صریحِ کارت: «not live account»). | `STORE.paper.equity` |

جدولِ زیرینِ صفحه همان جدولِ [Markets](markets.md) است، محدود به ۸۰ ردیفِ برتر.

## صفحاتِ مرتبط

- **[Markets](markets.md)** — نسخه‌ی کاملِ همین جدول با فیلترِ بیشتر.
- **[Portfolio](../trader/portfolio.md)** — جزئیاتِ equityِ Paper.
