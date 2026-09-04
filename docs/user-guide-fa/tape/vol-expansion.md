# نوسان‌سنجِ Vol Expansion (`/vol-expansion`)

[← فهرست](../README.md) · گروه ناوبری: **Tape**

## این صفحه برای چیست؟

پایشِ «تغییرِ رژیمِ نوسان» روی کل بازارِ فیوچرزِ Ourbit — یعنی تشخیصِ اینکه نوسانِ مطلقِ یک نماد نسبت به رفتارِ ۷روزه‌ی خودش دارد بزرگ می‌شود یا نه. این صفحه **اسکنرِ فرصتِ ۲۴ ساعته نیست** و **تحرک (Activity) هم نیست** — سه مفهومِ متفاوت با کاربردِ متفاوت (نگاه کنید به [واژه‌نامه](../glossary.md)). نوسانِ زیاد به‌تنهایی به معنیِ خرید/فروش نیست.

منبع سند موجود: `docs/market/volatility-expansion.md` (بازبینی و تأیید شد در برابر کد فعلی؛ این سند همان مطالب را دقیق‌تر و با ارجاعِ خط کد ارائه می‌کند).

## منبع داده و تازگی

- API اصلی: `GET /api/v1/trading/vol-expansion` (اسکنر)، `/rankings`، `/heatmap`، `/signals`، `/{symbol}` (تحلیل کامل).
- محاسبه فقط روی کندل‌های کش‌شده (`STORE.klines`) انجام می‌شود؛ فچِ آنلاینِ اختصاصی ندارد.
- **پوششِ کاملِ بازار در Redis محدود است:** worker همه‌ی نمادهایی را که کندل دارد امتیازدهی می‌کند، اما `apps/api/app/storage/persist.py::_vol_expansion_payload` قبل از نوشتن در Redis آن را به بالاترین `signalScore` محدود می‌کرد (پیش‌فرض ۱۲۰ نماد). این محدودیت اخیراً با یک لایه‌ی سبک «scan» برای کل جهانِ نمادها اصلاح شده (مرتبط با تسکِ جداگانه‌ی «Vol Expansion coverage» — رجوع کنید به تغییرات همین بخش در تاریخِ commit) تا فیلترها/مرتب‌سازی روی کل بازار کار کند، نه فقط ۱۲۰ نمادِ برتر از نظرِ امتیاز.
- **Freshness** (`LIVE`/`DELAYED`/`STALE`/`NO_DATA`) از `_freshness()` در `engine.py` می‌آید — همان آستانه‌های ۱۵/۹۰/۶۰۰ ثانیه‌ی واژه‌نامه.

## جدولِ متریک‌ها

| فیلد نمایشی | معنی و فرمولِ دقیق | ارجاع کد |
|---|---|---|
| **Price / Change 5m/15m/1h/4h/24h** | `signedChange` هر بازه = `close/open − 1` روی آخرین کندلِ بسته‌ی همان تایم‌فریمِ بومی (Min5/Min15/Min60/Hour4/Day1). `24h` علاوه‌بر این از `riseFallRate` تیکر هم استفاده می‌کند اگر موجود باشد. | `engine.py::_tf_change_pack`, خط ۴۹-۶۴ و ۲۲۷-۲۳۵ |
| **12h** | چون Ourbit کندلِ بومیِ ۱۲ساعته ندارد، از ۱۲ کندلِ Min60 مشتق می‌شود (`source: derived_min60`). | خط ۱۰۴-۱۲۷ |
| **volatilityRatio** | ⚠️ **فرمولِ مخصوصِ این صفحه، متفاوت از Activity** — `میانگینِ |تغییر| روی ~۱ساعتِ اخیر ÷ میانگینِ |تغییر| روی ۷ روزِ اخیر`. جزئیاتِ کامل و تفاوت با فرمولِ Activity در [واژه‌نامه](../glossary.md#volatility-ratio-collision). | `engine.py:144-148`, `vol_expansion/metrics.py:53-65` |
| **Volatility ratio heatmap** (جدولِ رنگی روی صفحه‌ی اصلی) | برای ستون‌هایی که ردیفِ اختصاصی محاسبه شده، همان `volatilityRatio` بالا؛ برای بقیه‌ی ستون‌ها، فرمولِ جایگزین: `میانگینِ |تغییر| روی ۲۰ کندلِ بومیِ همان ستون ÷ همان baseline ۷روزه (که از ردیفِ ۱۵دقیقه‌ای گرفته می‌شود)`. یعنی هر ستون پنجره‌ی «جاری» خودش را دارد ولی baseline بینِ همه‌ی ستون‌ها **مشترک** است. | `engine.py::matrix_for`, حدود خط ۴۷۰-۴۹۷، فرمولِ جایگزین در `_tf_change_pack`'s `avgAbsoluteChange = avg_absolute_change(kl, 20)` |
| **volatilityAcceleration / accelerationComposite** | میانگینِ وزنیِ نسبت‌های رشدِ نوسان روی نردبانِ کاملِ بازه‌ها (۱h→۶h→۱۲h→۲۴h→۳D→۷D→۳۰D)، با وزنِ بیشتر برای بازه‌های کوتاه‌تر، ضربدرِ یک گیتِ نرمِ «ارتباط با اهرمِ مجازِ نماد» (اگر رنجِ فعلی خیلی کمتر از حداقلِ رنجِ مرتبط برای آن ردیفِ اهرم باشد، امتیاز کاهش می‌یابد). سقفِ امتیاز ۱۵ از ۱۰۰. | `features.py::acceleration_ladder`, `vol_expansion/engine.py` (فراخوانی نزدیکِ خط ۱۵۰) |
| **directionalEfficiency** | رجوع به [واژه‌نامه](../glossary.md#directional-efficiency). | `vol_expansion/metrics.py::directional_efficiency` |
| **volumeRatio / volumeZscore / volume / avgVolume** | از `compute_features()` می‌آید — یعنی همان `relative_volume` مشترکِ واژه‌نامه (نوشنالِ دلاری، نه تعدادِ قرارداد). **تغییرِ شکسته‌ی اخیر:** قبلاً محاسبه‌ی محلیِ جدا داشت، الان از منبعِ مشترک می‌آید. | `engine.py:161-171`؛ تاریخچه در `docs/market/volatility-expansion.md` changelog ۲۰۲۶-۰۹-۰۳ |
| **ATR / ATR% by timeframe** | ATR مطلق (واحدِ قیمت، غیرقابل‌مقایسه بین نمادها) و ATR% (`ATR/قیمت×۱۰۰`) روی ۵m/15m/1h/4h/24h از همان `compute_features()`. برای انتخابِ `trail_atr_timeframe` در سیاستِ خروج. | `engine.py::atr_by_timeframe`؛ نمایش در `vol-expansion/[symbol]` |
| **oiChange / oiChanges / oiRegime** | رجوع به [واژه‌نامه](../glossary.md#open-interest). `oiChanges` علاوه‌بر تغییرِ فوری، تقریب‌هایی برای ۱۵m/1h/4h/24h از تاریخچه‌ی OI محلی می‌سازد. | `engine.py:174-187, 308-325` |
| **signalScore / scoreBreakdown** | جمعِ وزنیِ ۷ مؤلفه از ۱۰۰: نوسان(۲۵)، شتابِ نوسان(۱۵)، هم‌جهتیِ چندتایم‌فریمی(۲۰)، بازدهیِ جهت‌دار(۱۵)، حجم(۱۰)، تأییدِ OI(۱۰)، فشردگیِ نقدشوندگی(۵). مؤلفه‌های نامعتبر حذف و باقی وزن‌ها بازتوزیع می‌شوند. | `vol_expansion/score.py::score_breakdown` (رجوع از `engine.py` خط ۱۹۲-۲۰۹) |
| **signalState** | `NORMAL → EARLY_EXPANSION → CONFIRMED_EXPANSION → EXTREME → EXHAUSTION → NORMALIZATION` — ماشین‌حالتِ وابسته به حالتِ قبلی، نه فقط آستانه‌ی لحظه‌ای. | `vol_expansion/score.py::classify_state` |
| **direction** | `LONG_BIAS`/`SHORT_BIAS`/`NEUTRAL`/`NOISE` — از ترکیبِ هم‌جهتیِ چندتایم‌فریمی و بازدهیِ جهت‌دار؛ اگر کارایی پایین باشد حتی با علامتِ واضح، `NOISE` برمی‌گردد (یعنی حرکت هست ولی «تمیز» نیست). | `vol_expansion/score.py::classify_direction` |
| **coverage** | `FULL`/`PARTIAL`/`SPARSE`/`BOOTSTRAP` — طبقِ [واژه‌نامه](../glossary.md#coverage). | `engine.py:237-243` |
| **maxLeverage / leverageTier / minRelevantRangePct** | از جدولِ اهرمِ Ourbit (`app/trading/vol_expansion/leverage.py`) — صرفاً برای «آیا این مقدار رنج برای این نماد قابل‌توجه است؟»، **نه** دروازه‌ی پذیرشِ نماد (Symbol Admission Gate) که چیزِ دیگری است. | `leverage.py::leverage_meta_for` |

## Alerts / Signal Score panel

فهرستِ رخدادهای تغییرِ حالت (`VOL_EXPANSION_STATE`) وقتی `signalState` یک نماد عوض می‌شود — لیستِ خام، بدون فیلترِ کیفیت.

## این صفحه چه چیزی را **نشان نمی‌دهد**

- جهتِ نوسان را «پیش‌بینی» نمی‌کند — فقط رژیمِ فعلی را برچسب می‌زند.
- بدونِ تأییدِ حجم/OI/کارایی، نوسانِ بالا می‌تواند صرفاً نویز باشد؛ `signalScore` بالا لزوماً یعنی «فرصت» نیست.
- در توپولوژیِ تولیدِ واقعی (worker و API به‌صورتِ دو پردازشِ جدا)، صفحه فقط چیزی را می‌بیند که از طریقِ کشِ Redis رد شده — به همین دلیل «محدودیتِ پوششِ Redis» بالا مهم است.

## صفحاتِ مرتبط با نامِ مشابه اما فرمولِ متفاوت

- **[Activity](activity.md)** — `volatilityRatio` آنجا کاملاً فرمولِ دیگری دارد (ATR-based). حتماً بخشِ [واژه‌نامه](../glossary.md#volatility-ratio-collision) را ببینید.
- **[Leverage](leverage.md)** — همان جدولِ `leverage_meta_for` را برای نمایشِ مستقلِ سطوحِ اهرم استفاده می‌کند.
- **[Chart](../markets/chart.md)** — همین امتیازِ زنده را روی نمودارِ قیمت به‌صورتِ اورلی نشان می‌دهد (Predictive WATCH، نه سیگنالِ معامله).
