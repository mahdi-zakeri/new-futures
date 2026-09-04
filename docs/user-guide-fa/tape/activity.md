# تحرکِ بازار — Activity (`/activity`)

[← فهرست](../README.md) · گروه ناوبری: **Tape**

## این صفحه برای چیست؟

اندازه‌گیریِ «شدتِ کندلِ بسته‌ی فعلی» روی هر تایم‌فریم، نسبت به تاریخچه‌ی **خودِ همان نماد** روی همان تایم‌فریم — نه نسبت به بقیه‌ی بازار. عنوانِ فارسیِ رسمی در UI: «تحرک بازار». این صفحه **جایگزینِ امتیازِ فرصت (opportunity) نیست** و **سیگنالِ معامله نیست** (`docs/market/market-activity.md`، تأییدشده در برابر کدِ فعلی).

## منبع داده و تازگی

- API: `GET /api/v1/trading/activity` (اسکنر با فیلترِ board/liquidity/direction/state)، `/activity/matrix` (جدولِ چندتایم‌فریمی).
- محاسبه در `apps/api/app/trading/activity/score.py::score_timeframe`، فقط روی کندل‌های **بسته‌شده**.
- **محدودیتِ پوششِ Redis (مهم):** در توپولوژیِ واقعیِ تولید (worker جدا از API)، `apps/api/app/storage/persist.py::cache_trading` قبل از نوشتن در Redis به‌صورت `dict(list(store.activity.items())[:max_activity])` برش می‌زند — یعنی **به ترتیبِ درجِ دیکشنری، نه حتی به‌ترتیبِ امتیاز** (پیش‌فرضِ `redis_cache_max_activity_symbols=80`). این یعنی صفحه‌ی Activity در دیپلویِ واقعی معمولاً فقط زیرمجموعه‌ای از کل بازار (نه لزوماً نمادهای پرتحرک‌تر) را می‌بیند. این باگِ همان‌الگو با محدودیتِ قدیمیِ Vol Expansion است؛ در تسکِ رفعِ Vol Expansion به‌عنوانِ موردِ مشابهِ خارج از محدوده گزارش شده بود، اما تا این نگارشِ سند هنوز برایِ Activity برطرف نشده.
- تایم‌فریم‌ها: 1m, 5m, 15m, 30m, 1h, 4h, 1d. ingest ۱دقیقه‌ای فقط برای نمادهای واچ‌لیست انجام می‌شود.

## جدولِ متریک‌ها

| فیلد | معنی و فرمول | ارجاع کد |
|---|---|---|
| **activityScore** | امتیازِ «نسبی» (پیش‌فرضِ مرتب‌سازیِ UI) — ترکیبِ وزنیِ ۹ مؤلفه (زیر)، هرکدام با `tanh` به ۰-۱۰۰ مقیاس شده تا حرکت‌های خیلی بزرگ به‌آرامی به سقف برسند، نه پرشی. | `activity/score.py::score_timeframe`, `_blend` (خط ۲۵۸-۲۹۰) |
| ├─ price_movement (وزن ۰٫۲۰) | `|تغییرِ close/open کندلِ آخر| نسبت به میانه‌یِ همین مقدار روی ۵۰ کندلِ قبل` | خط ۸۱-۸۴ |
| ├─ relative_volatility (وزن ۰٫۲۰) | ⚠️ **همان فرمولِ ATR-based کامپیوت‌فیچرز است** (`volatility_ratio`) — نگاه کنید به [واژه‌نامه](../glossary.md#volatility-ratio-collision)، **متفاوت** از فیلدِ هم‌نامِ Vol Expansion. | خط ۱۰۷-۱۱۱ |
| ├─ relative_volume (وزن ۰٫۲۰) | همان `relative_volume`ِ مشترکِ واژه‌نامه (نوشنالِ دلاری). | خط ۱۰۰-۱۰۴ |
| ├─ range_expansion (وزن ۰٫۱۰) | نسبتِ رنجِ high-low کندلِ آخر به میانه‌ی رنجِ ۵۰ کندلِ قبل. | خط ۸۷-۹۰ |
| ├─ momentum (وزن ۰٫۱۰) | ترکیبِ `|ROC| + |شیبِ EMA|×۵۰ + |شتابِ قیمت|×۲۰`. | خط ۱۱۶-۱۲۲ |
| ├─ trade_activity/oi_activity/session_activity/liquidation_activity (هرکدام ۰٫۰۵) | معمولاً `UNAVAILABLE`/`NOT_SUPPORTED` تا داده‌ی موردنیاز (EWMA معاملات، اسنپ‌شاتِ OI قبلی، بیس‌لاینِ سشن) آماده شود؛ در این حالت وزنشان از مخرج کسر می‌شود. | خط ۱۲۴-۱۴۳ |
| **absoluteActivityScore / priceActivityScore / futuresActivityScore** | نسخه‌های دیگری از همان ترکیب، با زیرمجموعه/معیارِ متفاوتِ مؤلفه‌ها (مطلق به‌جای نسبی، فقط مؤلفه‌های قیمتی، فقط مؤلفه‌های فیوچرزی). UI پیش‌فرض `activityScore` (نسبی) را نشان می‌دهد. | خط ۱۶۸-۱۷۳ |
| **relativePercentile** | جایگاهِ صدکیِ `activityScore` فعلی در حلقه‌ی ذخیره‌شده‌ی امتیازهای خودِ همین نماد (پیش‌فرض تا ۲۰۰ نمونه). | خط ۱۷۶-۱۷۸ |
| **category** | `VERY_HIGH ≥۹۰`, `HIGH ≥۷۵`, `MEDIUM ≥۵۰`, `LOW ≥۲۵`, `VERY_LOW` — روی `activityScore`. | `activity/schema.py::category_of` |
| **state** | `EXTREME` (فقط اگر `VERY_HIGH` و `coverage=FULL`)، `EXPANDING` (شتابِ صعودی و امتیاز≥۵۰)، `ACTIVE` (`HIGH`/`VERY_HIGH`)، `QUIET` (`VERY_LOW`)، وگرنه `NORMAL`. | خط ۱۹۴-۲۰۳ |
| **direction** | `BULLISH`/`BEARISH`/`NEUTRAL` از علامتِ تغییرِ کندلِ آخر (آستانه ۰٫۰۵٪). این یک **برچسبِ جهت**، نه یک سیگنالِ ورود. | خط ۲۰۵-۲۱۰ |
| **regimeType** | `TREND_UP`/`TREND_DOWN`/`RANGE` از `app.trading.regime.ema_trend` — مستقل از موتورِ امتیازدهیِ تحرک. | خط ۹۴ |
| **weight** | `min(volatilityRatio, volumeRatio)` — این فیلد **در همین ماژول پر نمی‌شود**؛ بعداً توسط `refresh_activity()` از نسبت‌های همینک‌کش‌شده‌یِ Vol Expansion پر می‌شود (مستندِ تسکِ Vol Expansion coverage: «Tier A: top-N admitted symbols by weight = min(volatilityRatio, volumeRatio)»، `apps/api/app/api/trading.py:163`). | خط ۲۳۶ |
| **activityAcceleration** | `true` اگر امتیازِ نسبی نسبت به اسنپ‌شاتِ قبلی حداقل ۲۵ واحد رشد کند، یا (امتیازِ قبلی>۰ و نسبتِ رشد≥۱٫۵ و امتیازِ فعلی≥۴۰). | خط ۱۸۲-۱۸۷ |
| **activityBreakout** | `true` اگر `relativePercentile ≥ 97`. در `coverage=PARTIAL` همیشه `false` است (حتی اگر عددی محاسبه شود). | خط ۱۸۸-۱۹۲ |
| **highActivityHighRisk** | نامایع + دستهٔ HIGH/VERY_HIGH → `true` (اسپرد بالا یا نقدشوندگیِ نامعتبر یا نوسنالِ ۲۴ساعته زیرِ آستانه). | خط ۲۱۲-۲۱۹ |
| **pattern** (SHORT_EXPLOSION / SUSTAINED / HTF_EXPANSION / FULL_EXPANSION / EXHAUSTION) | یک قانونِ قطعی روی ترکیبِ دستهٔ چند تایم‌فریمِ همان نماد در ردیفِ ماتریس (نه امتیازدهیِ جداگانه). | `activity/score.py::detect_pattern`, خط ۲۹۳-۳۲۵ |

## Boards (سربرگ‌های `board=`)

`activity` (پیش‌فرض، امتیازِ کلی)، `price_movement`، `volatility`، `volume_anomaly`، `momentum`، `oi_activity`، `liquidation_activity` (همیشه خالی — `NOT_SUPPORTED`). هرکدام همان مؤلفه‌ی مربوطه را برای مرتب‌سازی به‌کار می‌برند، نه امتیازِ ترکیبی.

## Cross-timeframe heatmap

یک سلول به ازای هر (نماد، تایم‌فریم) — رنگِ سلول از `weight`ِ همان سلول (نگاه کنید بالا) و `regimeType` می‌آید، **نه** `activityScore` مستقیماً.

## این صفحه چه چیزی را نشان نمی‌دهد

- تحرک ≠ فرصت. یک نماد می‌تواند تحرکِ بالا داشته باشد بدون اینکه سیگنالِ معتبری برایش وجود داشته باشد.
- `weight` تا وقتی Vol Expansion آن نماد را محاسبه نکرده، پر نمی‌شود — یعنی رنگِ heatmap می‌تواند برای نمادهای تازه دیده‌شده خالی بماند.
- به دلیلِ محدودیتِ کشِ Redis (بالا)، لیستِ نمادهای این صفحه لزوماً کاملِ بازار نیست.

## صفحاتِ مرتبط با نامِ مشابه اما فرمولِ متفاوت

- **[Vol Expansion](vol-expansion.md)** — `volatilityRatio` آنجا فرمولِ کاملاً متفاوتی دارد (نسبتِ ۷روزه به‌جای نسبتِ ATR). جزئیات در [واژه‌نامه](../glossary.md).
- **[Funnel](../signals/funnel.md)** — Stage 1 آن دقیقاً از همینجا (`store.activity.keys()`) شروع می‌شود، پس همین محدودیتِ پوششِ Redis را هم به ارث می‌برد.
- **[Flow](flow.md)** — از همان `compute_features()` برای `relativeVolume` استفاده می‌کند (فرمولِ یکسان)، ولی امتیازِ نهاییِ Flow کاملاً مستقل و متفاوت است.
