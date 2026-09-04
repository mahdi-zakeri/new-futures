# استراتژی‌ها — Strategies (`/strategies`, `/strategies/[id]`)

[← فهرست](../README.md) · گروه ناوبری: **Signals**

## این صفحه برای چیست؟

کاتالوگِ استراتژی‌های قانون‌محورِ نسخه‌دار — «Versioned rule strategies. Parameters are JSON, not hidden model weights» (متنِ صریحِ صفحه). امکانِ ساختِ استراتژیِ سفارشی (ترکیبِ AND از شرط‌ها) هم هست.

## منبع داده و تازگی

- API: `GET /api/v1/trading/strategies` (کاتالوگ، بدونِ Poll)، `GET /api/v1/trading/strategies/{id}` (جزئیات).
- استراتژیِ سفارشی **فقط در حافظه** ذخیره می‌شود — با ری‌استارتِ سرور از بین می‌رود (بدونِ پایگاه‌دادهٔ ماندگار).

## جدولِ متریک‌ها

| فیلد | معنی | ارجاع کد |
|---|---|---|
| **health.status** | `HEALTHY→WARNING→DEGRADED→DISABLED` — بر اساسِ قدیمی‌بودنِ داده، افتِ سرمایه، نرخِ‌بردِ اخیر (<۳۵٪ با نمونه‌ی کافی)، expectancyِ منفی. | `app/trading/health.py::health` |
| **health.recentWinRate / recentExpectancy** | روی ۲۰ معامله‌ی آخرِ بسته‌شده‌ی همین استراتژی. | همان‌جا |
| **layers** | فقط برای `mtf_trend_continuation` پر می‌شود (لایه‌های تصمیم‌گیریِ آن استراتژی)؛ برای بقیه خالی است. | `strategies.py::STRATEGIES` |

## Trailing stop — `trail_atr_timeframe`

هیچ صفحه‌ای در UI فیلدهای `LifecyclePolicy` (از جمله `trail_kind` / `trail_atr_multiplier` / `trail_atr_timeframe`) را ویرایش نمی‌کند. این یک کارِ جداست.

تا آن موقع:

- ATR چندتایم‌فریمی را روی `/vol-expansion/[symbol]` ببینید (جدول ATR by timeframe).
- مقدار را از API بگذارید: برای continuation، `config.trail_atr_timeframe` مثلاً `"4h"`؛ برای استراتژی سفارشی، `POST /api/v1/trading/strategies` با `config.lifecyclePolicy.trail_atr_timeframe`.
- `None` / حذف فیلد = رفتار فعلی (ATR همان تایم‌فریمِ مانیتورینگِ سیگنال).
- تایم‌فریمِ بالاتر = تریلِ پهن‌تر، نویز کمتر، سودِ بیشتری را پس می‌دهد. تایم‌فریمِ پایین‌تر = تریلِ تنگ‌تر، محافظتِ سریع‌تر، احتمالِ استاپِ زودرس روی روند.

## این صفحه چه چیزی را نشان نمی‌دهد

- نسخه‌بندی صرفاً شماره‌گذاریِ تغییرِ منطقِ استراتژی است، نه یک هشدارِ ریسک.

## صفحاتِ مرتبط

- **[Signals](signals.md)** — سیگنال‌های واقعاً تولیدشده توسطِ همین استراتژی‌ها.
- **[Funnel](funnel.md)** Stage 4 — از همان کاتالوگِ `direction`/`kind` برای مسیریابیِ رژیم→استراتژی استفاده می‌کند.
- **[Backtests](backtests.md)** — اجرایِ همین استراتژی‌ها روی داده‌ی تاریخی.
