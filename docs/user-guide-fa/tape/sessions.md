# نشستِ‌های معاملاتی — Sessions (`/sessions`)

[← فهرست](../README.md) · گروه ناوبری: **Tape**

## این صفحه برای چیست؟

نمایشِ نشست‌های اصلیِ بازار (آسیا/لندن/نیویورک)، هم‌پوشانیِ آن‌ها، و آمارِ سیگنال/نوسان/حجم به‌ازای هر نشست.

## منبع داده و تازگی

- API: `GET /api/v1/trading/sessions/dashboard?metric=...` — Poll هر ۵ ثانیه.
- پنجره‌های نشست: `Asia (Asia/Tokyo, 09:00–18:00)`، `London (Europe/London, 08:00–16:30)`، `New York (America/New_York, 09:30–16:00)` — با IANA timezone و DST واقعی محاسبه می‌شوند.
- ⚠️ **ساعت‌های نمایش‌داده‌شده روی این صفحه (کلاک‌های محلی) با افستِ ثابتِ +۳:۳۰ نمایش داده می‌شوند** — این یک شیفتِ نمایشیِ ثابت است، نه IANA/DST-aware؛ فقط محاسبه‌ی خودِ پنجره‌های نشست (باز/بسته بودن) از IANA/DST واقعی استفاده می‌کند.

## جدولِ متریک‌ها

| فیلد | معنی و فرمول | ارجاع کد |
|---|---|---|
| **overlap / overlapLive** | تقاطعِ زمانیِ دو نشست (`ASIA_LONDON` یا `LONDON_NEW_YORK`) — محاسبه‌ی هندسیِ واقعیِ بازه‌ها، نه حدس. | `app/trading/sessions.py::overlap_status` |
| **live.avgVolatility / avgVolume / avgChange / breakouts** | میانگین/شمارشِ ساده روی `STORE.intel` برای نشست‌های **درحال‌حاضر باز** — این اعداد را خودِ ماژولِ Sessions نمی‌سازد، فقط میانگین می‌گیرد؛ منبعِ اصلیِ `scores.volatility` و مشابه، موتورِ امتیازدهیِ اصلیِ بازار است (سندِ [Markets](../markets/markets.md)). | `app/trading/session_analytics.py::_intel_stats` |
| **avgConfidence** (روی هر کارتِ نشست) | میانگینِ `confidenceScore` سیگنال‌هایی که برچسبِ آن نشست را دارند. | `_signal_stats` |
| **compare (Overlap vs solo)** | ۵ سطرِ مجزا: هم‌پوشانیِ لندن-نیویورک، فقط-لندن، فقط-نیویورک، فقط-آسیا، هم‌پوشانیِ آسیا-لندن — با تفاضلِ مجموعه‌ای روی برچسبِ سیگنال‌ها. | `session_analytics.py:135-189` |
| **heatmapSignals / heatmapBacktests** | گروه‌بندیِ سیگنال‌ها یا بک‌تست‌ها بر اساسِ (استراتژی × نشست). | `session_analytics.py:72-112` |

## این صفحه چه چیزی را نشان نمی‌دهد

- ⚠️ **نشست بسته بودن، به‌صورتِ پیش‌فرض معامله را مسدود نمی‌کند.** طبقِ مستنداتِ موجود (`docs/market/sessions.md`)، تگِ نشست فقط برای نمایش/تحلیل است؛ هیچ‌کدام از استراتژی‌های فعلی به‌صورتِ پیش‌فرض فیلترِ نشست را به‌عنوانِ گیتِ سخت اعمال نمی‌کنند.
- `avgVolatility`/`avgVolume` را خودِ این صفحه محاسبه نمی‌کند؛ صرفاً میانگینِ اعدادی است که موتورِ امتیازدهیِ اصلیِ بازار ([Markets](../markets/markets.md)) از قبل ساخته.

## صفحاتِ مرتبط

- **[Markets](../markets/markets.md)** — منبعِ `scores.volatility`/`scores.volume`/`change24h` استفاده‌شده در KPIهای این صفحه.
- **[Signals](../signals/signals.md)** — منبعِ `confidenceScore` استفاده‌شده در میانگین‌های این صفحه.
