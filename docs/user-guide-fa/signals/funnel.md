# قیفِ کندوکاوِ نماد — Funnel (`/funnel`)

[← فهرست](../README.md) · گروه ناوبری: **Signals**

## این صفحه برای چیست؟

نمایشِ گام‌به‌گامِ اینکه از کلِ نمادهای پذیرفته‌شده، چطور به یک لیستِ کوچک از (نماد، استراتژی)ِ واقعاً بررسی‌شده می‌رسیم — چرا هر نماد در هر مرحله حذف شد یا ماند. **فقط با درخواستِ کاربر اجرا می‌شود، زمان‌بندی‌شده/پیش‌محاسبه‌شده نیست.** هیچ فرمولِ گیت/امتیاز/رتبه‌بندیِ جدیدی اینجا تعریف نمی‌شود؛ این صفحه صرفاً orchestration روی توابعِ از‌قبل‌موجود است (کامنتِ خودِ کد: «no gate threshold, activity score, or ranking formula is reimplemented here»، `apps/api/app/trading/funnel/engine.py`).

## منبع داده و تازگی

- API: `GET /api/v1/trading/funnel?timeframe=&top_k=&min_activity_score=&min_weight=`.
- هیچ کشی ندارد — هر بار «Run funnel» زده شود، ۵ مرحله از نو روی وضعیتِ لحظه‌ایِ `STORE` اجرا می‌شود؛ Stage 5 حتی ممکن است کندلِ تازه از Ourbit بگیرد (`_ensure_klines`).

## پنج مرحله (دقیقاً به همان ترتیب کد)

| مرحله | نام | ورودی → خروجی | منطق دقیق | ارجاع کد |
|---|---|---|---|---|
| **۱** | Eligibility | — → نمادهای «پذیرفته» | `sorted(store.activity.keys())` — یعنی همان نمادهایی که [Activity](../tape/activity.md) اخیراً امتیازدهی کرده. ⚠️ **همین‌جا محدودیتِ پوششِ کشِ Redisِ Activity (پیش‌فرض ۸۰ نماد، به‌ترتیبِ درجِ دیکشنری) به کلِ قیف به ارث می‌رسد** — کامنتِ خودِ کد این را صریحاً اعتراف می‌کند: «not something this funnel changes». | `funnel/engine.py::stage1_eligibility`, خط ۴۹-۵۹ |
| **۲** | Activity screening | پذیرفته‌ها → رتبه‌بندی‌شده‌ها | رتبه‌بندی بر اساسِ `weight` (از ZSET ردیس `activity:weight:{tf}` یا fallback حافظه) = `min(volatilityRatio, volumeRatio)`؛ فیلترِ `min_weight`/`min_activity_score`؛ برش به `top_k` (پیش‌فرض ۵۰). | خط ۶۵-۱۳۰ |
| **۳** | Cross-timeframe coherence | → فقط الگوهای «هم‌جهت» | نگه‌داشتنِ نمادهایی که `pattern`شان (از [Activity](../tape/activity.md)، مثلِ `SUSTAINED`/`FULL_EXPANSION`) داخلِ لیستِ پیش‌فرضِ الگوهای «هم‌راستا» باشد. | خط ۱۳۶-۱۵۳ |
| **۴** | Strategy routing | → کاندیدِ استراتژی | برای هر نماد، `regimeType`ِ همان تایم‌فریم (از Activity) خوانده می‌شود؛ استراتژی‌هایی که فیلدِ `direction`/`kind` خودشان با آن رژیم سازگار است، کاندید می‌شوند (TREND_UP↔LONG غیرِمین‌ریورژن، TREND_DOWN↔SHORT غیرِمین‌ریورژن، RANGE↔مین‌ریورژن). | خط ۱۵۹-۱۹۲ |
| **۵** | Live gate evaluation | جفت‌های (نماد،استراتژی) → پاس/فیل | برای هر جفت، کندل‌های لازم (در صورتِ نبود، به‌صورتِ آنی از Ourbit گرفته می‌شود)، `slice_completed` (حذفِ کندلِ بازِنشده تا همین لحظه — بدونِ نگاهِ به آینده)، سپس `evaluate_all()` همان موتورِ استراتژیِ واقعی (`app/trading/strategies.py`) روی آن اجرا می‌شود. `pass`/`ruleScore`/`confidence`/`conditions` مستقیماً از همان موتور می‌آید. | خط ۲۶۷-۳۲۴ |

### near-miss (چرا رد شد، چقدر مانده بود)

در Stage 5، برای هر جفتِ رد‌شده، `_near_miss` به‌صورتِ مستقل آستانه‌های تک‌عددیِ مستندشده را از `cfg` می‌خواند و `actual` را با آن مقایسه می‌کند تا بگوید «چقدر تا پاس‌شدن فاصله داشت» (`missedBy`). این صرفاً **نمایشی/تشخیصی** است — تصمیمِ نهاییِ pass/fail همیشه از خودِ `evaluate_all()` می‌آید، نه از این محاسبه‌ی موازی (کامنتِ کد: «Presentation/diagnostic only; row["pass"] from evaluate_all() remains the sole authority»).

## کنترل‌های صفحه

- **timeframe**: 5m/15m/1h/4h — تایم‌فریمِ Stage 2 به بعد.
- **top_k**: سقفِ Stage 2 (پیش‌فرض ۵۰).
- **min_activity_score / min_weight**: فیلترهای اختیاریِ Stage 2.
- **Show eliminated**: نمونه‌ای (پیش‌فرض تا ۱۵ مورد) از حذف‌شده‌های همان مرحله، به‌همراهِ `reason`.
- **truncatedPairs**: اگر تعدادِ جفت‌های (نماد،استراتژی) ورودیِ Stage 5 از `max_stage5_pairs` (پیش‌فرض ۶۰) بیشتر شود، مازاد بدونِ ارزیابی کنار گذاشته می‌شود — این عدد را صفحه گزارش می‌دهد.

## این صفحه چه چیزی را نشان نمی‌دهد

- خروجیِ Stage 5 = «سیگنالِ فعال» نیست؛ صرفاً یعنی «اگر الان بررسی شود، طبقِ قواعدِ استراتژی پاس/فیل می‌شود». تولیدِ سیگنالِ واقعی جای دیگری اتفاق می‌افتد.
- چون Stage 1 از `store.activity` شروع می‌شود، اگر نمادی هنوز در Activity ظاهر نشده (یا به‌خاطرِ محدودیتِ کشِ ردیس دیده نشده)، اصلاً وارد قیف نمی‌شود — حتی اگر واجدِ شرایط باشد.

## صفحاتِ مرتبط

- **[Activity](../tape/activity.md)** — منبعِ مستقیمِ Stage 1/2/3/4 (پذیرش، weight، pattern، regimeType).
- **[Strategies](strategies.md)** — همان `STRATEGIES`/`evaluate_all()` که Stage 4/5 استفاده می‌کنند.
- **[Signals](signals.md)** — سیگنال‌های واقعاً تولیدشده (جدا از این اجرایِ on-demand).
