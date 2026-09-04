# سیاستِ داده‌ی آنلاین — Online (`/online`)

[← فهرست](../README.md) · گروه ناوبری: **Ops**

## این صفحه برای چیست؟

⚠️ این صفحه یک **ویژگیِ معاملاتی نیست** — یک گیتِ سیاست‌گذاریِ فچِ داده است. «Feature enabled is not permission to download. Master switch, mode, per-feature online, source, type, symbol, timeframe, and budget all gate live fetches. Denied requests use cache» (متنِ صفحه).

## منبع داده و تازگی

- API: `GET /api/v1/online-data`، `PATCH` برای تغییرِ حالت — بدونِ Poll.

## جدولِ متریک‌ها

| فیلد | معنی | ارجاع کد |
|---|---|---|
| **currentlyConsuming** | فیچرهایی که الان اجازه‌ی فچ دارند (به‌جز فیچرهای محاسبه‌محضِ activity/vol_expansion/capital_flow/research_klines). | `app/online/policy.py::snapshot` |
| **recentDenied** | آخرین ۴۰ موردِ ردشده، با کدِ دلیل (`GLOBAL_OFF`, `CACHED_MODE`, `SYMBOL`, `THROTTLE`, `BUDGET`, …). | همان‌جا |
| **Symbol Admission Gate / tier1Count** | ماشین‌حالتِ اولویت: `RESTRICTED > RANK > UNUSUAL_VOL > VOLUME_THRESHOLD (با هیسترزیس) > NONE`. | `app/workers/admission.py::evaluate_admission` |

## این صفحه چه چیزی را نشان نمی‌دهد

- «Symbol Admission Gate» به‌طورِ پیش‌فرض غیرفعال است (`symbol_admission_gate_enabled=false`) — فعال‌بودنِ یک فیچر به معنیِ اجرا شدنِ این گیت نیست.

## صفحاتِ مرتبط

- **[System](system.md)** — وضعیتِ سلامتِ کلیِ زیرساخت.
