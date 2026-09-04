# آمارِ سیستم — System / Stats (`/system`)

[← فهرست](../README.md) · گروه ناوبری: **Ops** (با نامِ «Stats»)

## این صفحه برای چیست؟

سلامتِ زیرساخت — نه یک صفحه‌ی تحلیلِ بازار. وضعیتِ Redis/Postgres/ClickHouse، منابعِ میزبان (CPU/RAM/دیسک/شبکه)، ترافیکِ هر فیچر، و شمارشِ کلیِ سیگنال/paper/alerts.

## منبع داده و تازگی

- API: `GET /api/v1/system`، `GET /api/v1/system/traffic` — Poll هر ۳ ثانیه (خودِ صفحه هم می‌گوید «refresh 3s»).

## جدولِ متریک‌ها

| فیلد | فرمول | ارجاع کد |
|---|---|---|
| **وضعیتِ کلی** | اگر هرکدام از سه دیتابیس `down` باشد → `degraded`. | `apps/api/app/api/v1.py` |
| **CPU%** | از دو خواندنِ پیاپیِ `/proc/stat`: `۱۰۰×(۱−Δidle/Δtotal)`. | `app/observability/host.py` |
| **Data age** | ⚠️ ثانیه‌ی خام از آخرین رویدادِ تیکر، **بدونِ** برچسبِ LIVE/DELAYED/STALE — با کلاسیفایرِ freshnessِ [واژه‌نامه](../glossary.md#freshness) که در Vol Expansion/Activity استفاده می‌شود، **یکی نیست**. | `app/observability/metrics.py` |
| **traffic** | شمارنده‌ی تجمعی از شروعِ فرآیند (نه یک بازه‌ی چرخشی)، ادغام‌شده بینِ worker و API از طریقِ Redis. | `apps/api/app/api/v1.py::system_traffic` |

## این صفحه چه چیزی را نشان نمی‌دهد

- این آماره‌ها زیرساختی‌اند، نه سیگنالِ معاملاتی.

## صفحاتِ مرتبط

- **[Online](online.md)** — سیاستِ فچِ داده که ترافیکِ اینجا را تولید می‌کند.
