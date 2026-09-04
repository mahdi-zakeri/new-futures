# واژه‌نامه (Glossary)

این فایل مفاهیمی را توضیح می‌دهد که در چند صفحه‌ی مختلف اپ تکرار می‌شوند. هر سند تک‌صفحه‌ای در صورت نیاز به این فایل لینک می‌دهد تا توضیح یک مفهوم چند بار (و احتمالاً با اختلاف جزئی) تکرار نشود.

> **هشدار عمومی و مهم:** هیچ‌کدام از امتیازها/شاخص‌های این اپ (Score، Signal، Activity، Flow، Vol Expansion و…) توصیه‌ی خرید/فروش نیستند. همه‌جا این عبارت در کد و UI تکرار شده: *"Not a BUY/SELL signal"*. منطق تصمیم‌گیری معاملاتی (`strategies.py`, `risk.py`, `signals.py`) به‌صورت قطعی و بدون هوش مصنوعی اجرا می‌شود؛ هیچ مدل یادگیری ماشین در مسیر اصلی امتیازدهی/سیگنال نیست.

---

<a id="data-source"></a>
## داده زنده / کش‌شده / historical — منبع داده هر صفحه

این اپ سه نوع «منبع داده» کاملاً متفاوت دارد که هرگز نباید با هم قاطی شوند. کامپوننت `SourceBanner` (`apps/web/lib/ui/SourceBanner.tsx`) دقیقاً همین چهار حالت را روی صفحاتی که به آن نیاز دارند نشان می‌دهد:

| برچسب SourceBanner | معنی | متن هشدار دقیق در کد |
|---|---|---|
| **LIVE ACCOUNT** | تاریخچه‌ی واقعی حساب Ourbit (فقط خواندنی) | «Real Ourbit account history. Simulated paper fills are not included.» |
| **PAPER SIMULATION** | معامله‌ی شبیه‌سازی‌شده روی کتاب paper داخلی (`STORE.paper`) | «Simulated fills on the standing paper book. Not real Ourbit PnL, fees, or execution.» |
| **BACKTEST** | اجرای بک‌تست تاریخی، جدا از paper و جدا از حساب لایو | «Historical backtest runs. Not the standing paper book and not the live account.» |
| **MARKET DATA** | داده‌ی عمومی بازار (تیکر/کندل/OI و…)، بدون ارتباط به پوزیشن یا PnL حساب | «Public market data. Not account positions or PnL.» |

این سه/چهار جریان داده **هرگز با هم ترکیب نمی‌شوند** — مثلاً صفحه‌ی Performance صراحتاً یک منبع را در هر لحظه نشان می‌دهد، نه میانگین/جمع چندتایی (کامنت کد: *"One source per response — never a blend."*, `apps/api/app/api/trading.py`).

<a id="freshness"></a>
## Freshness — تازگی داده (LIVE / DELAYED / STALE / NO_DATA)

بسیاری از صفحات یک نشان تازگی («Freshness Badge») نشان می‌دهند که بر اساس فاصله‌ی زمانی از آخرین به‌روزرسانی‌ی `STORE` محاسبه می‌شود، نه یک فیلد ذخیره‌شده‌ی ثابت. الگوی رایج (مثلاً `apps/api/app/trading/vol_expansion/engine.py::_freshness`، و مشابه آن در `apps/api/app/api/trading.py` برای اسکنر Vol Expansion):

- `age < 15s` → **LIVE**
- `15s ≤ age < 90s` → **DELAYED**
- `90s ≤ age < 600s` → **STALE**
- بالاتر، یا اصلاً تیکری در `STORE` نبوده → **NO_DATA**

این آستانه‌ها را هر تابع freshness به‌صورت مستقل تعریف می‌کند — عدد دقیق ممکن است بین صفحات چند ثانیه فرق کند؛ سند هر صفحه در صورت وجود منبع freshness اختصاصی، آن را جداگانه ذکر می‌کند.

<a id="coverage"></a>
## Coverage — پوششِ داده (FULL / PARTIAL / SPARSE / BOOTSTRAP)

فیلد `coverage` نشان می‌دهد چه‌مقدار از ورودی‌های لازم برای یک محاسبه‌ی وزن‌دار در دسترس بوده‌اند — **نه** کیفیت سیگنال. الگوی مشترک (Activity: `apps/api/app/trading/activity/score.py`، Flow: `apps/api/app/trading/flow/score.py`، Vol Expansion: `apps/api/app/trading/vol_expansion/engine.py::score_symbol`):

- هر مؤلفه‌ی امتیاز یک وزن دارد؛ وزن مؤلفه‌هایی که `UNAVAILABLE`/`NOT_SUPPORTED` هستند از مخرج کسر می‌شود و امتیاز نهایی فقط روی وزنِ **در‌دسترس** (mass) بازتوزیع/نرمال می‌شود.
- اگر مجموع وزنِ در‌دسترس کمتر از یک آستانه‌ی حداقلی باشد (مثلاً Activity: کمتر از ۰٫۵۰)، `coverage` برابر `PARTIAL` می‌شود و برخی حالت‌های افراطی (مثل `EXTREME`) دیگر مجاز نیستند.
- `SPARSE`/`BOOTSTRAP` یعنی تاریخچه‌ی کندل به‌قدر کافی نیست (نه اینکه بازار آرام است) — این وضعیت **هرگز با یک عدد جعلی پر نمی‌شود**؛ فیلد `null`/`None` باقی می‌ماند.

## Relative Volume / حجم نسبی (`relativeVolume`, `relative_volume`, `volumeRatio`)

منبع مشترکِ تقریباً همه‌جای اپ: `app/trading/features.py::compute_features()`.

- **فرمول:** میانگین متحرک ساده‌ی ۲۰ کندلِ **بسته‌شده** روی حجم اسمی به دلار (`amount`، یعنی `kl.amount`) محاسبه می‌شود؛ سپس `relative_volume = amount کندل آخر / SMA(۲۰)`.
- **نکته‌ی مهم واحد (تغییر شکسته‌ی اخیر پروژه):** این فیلد از نسخه‌ی `v1.6` فیچر-انجین بر پایه‌ی **نوشنال دلاری (USDT notional)** است، نه تعداد قرارداد (`kl.vol`). قبلاً این باگ واحد وجود داشت و در چند صفحه (Activity، Vol Expansion) اصلاح شده — سند هر صفحه اگر رفرنس به این فیلد دارد، دقیقاً همین توضیح را می‌دهد.
- اگر داده‌ی `amount` گم یا صفر باشد، مقدار `UNAVAILABLE`/`None` برمی‌گردد — هرگز به‌صورت خاموش به تعداد قرارداد (`kl.vol`) سقوط نمی‌کند (fail-closed).
- همین منبع، `volume_zscore` (انحراف استاندارد نسبت به همان پنجره) و `volume_percentile`/`volume_class` را هم می‌سازد.

⚠️ **این فیلد را با `volatilityRatio` اشتباه نگیرید** — نام‌های شبیه هم دارند اما کاملاً بی‌ربط‌اند؛ یکی حجم است، دیگری نوسان.

<a id="volatility-ratio-collision"></a>
## ⚠️ نسبت نوسان — دو فرمول کاملاً متفاوت زیر یک نام مشترک

این مهم‌ترین منبع سردرگمی در کل اپ است. نام «volatilityRatio» / «Vol ratio» / «Volatility ratio heatmap» در **دو جای مختلف** با **دو فرمول کاملاً متفاوت** ظاهر می‌شود:

### فرمول ۱ — صفحه‌ی Activity (و هر جای دیگری که `compute_features()` صدا زده می‌شود: Flow, Funnel’s stage5 gates)

منبع: `app/trading/features.py:186-198` → `app/analytics/engine.py::atr_pct` (خط ۱۲۲-۱۳۴).

```
ATR جاری  = میانگین True Range روی ۱۴ کندل آخر (سری بسته‌شده‌ی همان تایم‌فریم)
ATR پایه  = همان ATR ولی روی سری‌ای که ۱۴ کندل آخر از آن حذف شده («۱۴ کندل قبل از پنجره‌ی جاری»)
volatility_ratio = ATR جاری / ATR پایه
```
یعنی: **نسبتِ ATR فعلی به ATR بلافاصله قبل از آن، روی همان تایم‌فریمی که صفحه انتخاب کرده.**

### فرمول ۲ — Vol Expansion (فیلد سطحِ ردیف `volatilityRatio`، و «Volatility ratio heatmap»)

منبع: `app/trading/vol_expansion/engine.py:144-148` (تابع `score_symbol`) و ستون‌های heatmap در `matrix_for` (همان فایل، حدود خط ۴۷۰-۴۹۷)، با فرمول پایه در `app/trading/vol_expansion/metrics.py:53-65`.

```
current_vol = میانگینِ |تغییرِ درصدیِ هر کندلِ بسته| در یک پنجره‌ی زمانیِ ثابت (پیش‌فرض ~۱ ساعت تقویمی، از کندل‌های Min15، در نبود آن Min60)
baseline_7d = همان میانگین ولی روی پنجره‌ی ۷ روز تقویمی
volatilityRatio = current_vol / baseline_7d
```

اگر ردیفِ اختصاصیِ آن تایم‌فریم در heatmap محاسبه نشده باشد، به‌جای بازمحاسبه‌ی current_vol روی ۱ ساعت، سلول از فرمول جایگزین زیر استفاده می‌کند:
```
current_col = میانگینِ |تغییر| روی ۲۰ کندلِ بومیِ همان ستون (مثلاً ۲۰ کندلِ 4h برای ستون «4h»)
baseline_7d = همان baseline_7d بالا (مشترک بین همه‌ی ستون‌ها، از ردیف ۱۵ دقیقه‌ای گرفته می‌شود)
```

### تفاوت‌های کلیدی که باید حواستان باشد

| | Activity / compute_features | Vol Expansion |
|---|---|---|
| مبنای اندازه‌گیری | True Range (شامل high/low، نه فقط close/open) | فقط \|close/open − 1\| هر کندل |
| مقایسه با چه چیزی | دوره‌ی **بلافاصله قبل** (۱۴ کندل قبلی) | یک baseline **۷ روزه‌ی تقویمی ثابت** |
| بستگی به تایم‌فریم انتخابی | بله — پنجره‌ها روی همان تایم‌فریم صفحه هستند | نه لزوماً — حتی وقتی روی تب «4h» هستید، معمولاً همان پنجره‌ی ~۱ ساعته به‌عنوان current استفاده می‌شود (مگر داده‌ی ۱ساعته در دسترس نباشد) |
| نوع سنجه | «نوسان الان نسبت به همین چند وقت پیش» (شتاب کوتاه‌مدت) | «نوسان الان نسبت به رفتار عادی ۷ روز اخیر» (رژیم بلندمدت) |

**نتیجه‌ی عملی:** یک عدد ۲٫۰ در ستون Activity یعنی «ATR این کندل تقریباً دو برابر ATرِ ۱۴ کندل قبل از آن است». همان عدد ۲٫۰ در Vol Expansion یعنی «نوسان مطلق کندل‌ها الان تقریباً دو برابر میانگین ۷ روز اخیر است». این‌ها را نمی‌توان مستقیماً با هم مقایسه کرد.

<a id="open-interest"></a>
## Open Interest (OI) — بهره‌ی باز

مقدار خام از فیلد `holdVol` تیکر Ourbit (یا `openInterest` در `intel`) خوانده می‌شود. `oiChange`/`oi_chg` همه‌جا به یک شکل محاسبه می‌شود: `(oi_now − oi_prev) / oi_prev` روی دو نمونه‌ی متوالیِ ذخیره‌شده در حافظه‌ی فرآیند (نه یک سری تاریخی رسمی از صرافی؛ صرفاً دو اسنپ‌شات پیاپی که این پردازش خودش گرفته). به همین دلیل OI-change در پردازش‌های تازه‌راه‌اندازی‌شده تا رسیدن دومین اسنپ‌شات `None`/`UNAVAILABLE` است.

`oiRegime` (POTENTIAL_NEW_LONGS / POTENTIAL_SHORT_COVERING/…) صرفاً یک **برچسبِ تحلیلی** از ترکیب علامتِ حرکت قیمت و علامتِ تغییر OI است (`app/trading/vol_expansion/metrics.py::oi_regime`) — **واقعیتی درباره‌ی پوزیشن‌های واقعی نیست**، فقط یک فرضیه‌ی قابل‌قبول از روی داده‌ی قیمت/OI است.

## Funding Rate

نرخ خام از تیکر Ourbit (`fundingRate`) خوانده می‌شود؛ محاسبه‌ی جدیدی روی آن انجام نمی‌شود مگر «سرعتِ» تغییر آن (`fundingVelocity = funding_now − funding_prev`) که در صفحه‌ی Flow دیده می‌شود.

## Signal Score در برابر Activity Score در برابر Signal Confidence

این سه، سه چیز کاملاً متفاوت‌اند با اسم‌های شبیه به هم:

- **Activity Score** (`/activity`): شدتِ حرکتِ کندلِ فعلی نسبت به تاریخچه‌ی خودِ همان نماد روی همان تایم‌فریم. مقیاس‌بندی با `tanh` (نه خطی) — به همین دلیل حرکت‌های خیلی بزرگ امتیاز را به‌آرامی به سقف ۱۰۰ می‌رسانند، نه به‌صورت جهشی.
- **Vol Expansion `signalScore`** (`/vol-expansion`): جمعِ وزنیِ ۷ مؤلفه (نوسان، شتاب نوسان، هم‌جهتیِ چندتایم‌فریمی، بازدهیِ جهت‌دار، حجم، تأیید OI، فشردگیِ نقدشوندگی) از ۱۰۰، مربوط به «رژیم نوسان»، نه قدرتِ یک سیگنالِ معاملاتی.
- **Signal Confidence / `confidenceScore`** (`/signals`, `/scanner`): امتیازِ استراتژیِ قانون‌محورِ یک سیگنالِ فعال/کاندید — از موتور استراتژی‌ها (`app/trading/strategies.py`) می‌آید، ربطی مستقیم به Activity Score یا Vol Expansion Score ندارد؛ جزئیات در سند صفحه‌ی Signals.

هیچ‌کدام از این سه امتیاز خرید/فروش نیستند.

<a id="directional-efficiency"></a>
## Directional Efficiency — بازدهیِ جهت‌دار

`app/trading/vol_expansion/metrics.py::directional_efficiency` (و نسخه‌ی مشابه در `features.py` برای برخی مسیرها): `|تغییرِ خالصِ close-to-close روی N کندل| ÷ مجموعِ |تغییراتِ مطلقِ هر کندل در همان بازه|`. عدد نزدیک ۱ یعنی حرکت «تمیز و یک‌طرفه» بوده (کم‌ترین رفت‌وبرگشت)؛ نزدیک ۰ یعنی نوسانِ رنج‌بازه‌ای پرنویز بدون پیشرفتِ خالص. **این یک شاخصِ کیفیتِ روند است، نه پیش‌بینیِ ادامه‌ی روند.**

<a id="rr-mfe-mae"></a>
## R:R، Realized R، MFE/MAE (صفحه‌ی Performance)

منبع: `app/trading/performance/rr.py` (فرمول‌های خودِ کد، عیناً):

- `plannedRr` = `|takeProfit − entry| / |entry − stop|`
- `realizedR` = حرکتِ قیمتیِ علامت‌دار ÷ فاصله‌ی استاپ (یعنی نتیجه‌ی واقعیِ معامله به واحدِ «چند برابرِ ریسکِ اولیه»)
- `maxFavorableR` (MFE) / `maxAdverseR` (MAE) = بهترین/بدترین فاصله‌ی قیمتی که طیِ عمرِ پوزیشن (به واحد R) لمس شده
- `captureEfficiency` = `realizedR / maxFavorableR` — چقدر از بهترین فرصتِ ممکن واقعاً «برداشت» شده

## Paper vs Live vs Backtest — چرا اعداد یکی نیستند

- **Paper**: پُرشدنِ سفارش‌ها به‌صورت شبیه‌سازی‌شده روی موتورِ داخلیِ `app/trading/paper.py`، بدون کارمزدِ واقعیِ صرافی، بدون slippage واقعی.
- **Live**: تاریخچه‌ی واقعیِ حساب از Ourbit (`app/trading/performance/ourbit_live.py`) — فقط خواندنی؛ این اپ **هرگز** سفارش نمی‌گذارد یا تغییر نمی‌دهد (`write_paths_denied` در `config.py` تمام مسیرهای نوشتنِ Ourbit را مسدود می‌کند).
- **Backtest**: اجرای تاریخی روی داده‌ی قدیمی، کاملاً جدا از هر دوی بالا؛ جزئیات در سند صفحه‌ی Backtests.

این سه معیارِ نمونه (sample size)، دوره‌ی زمانی، و حتی فرمول شمارشِ برخی رخدادها می‌توانند فرق داشته باشند — عددهای این سه صفحه را مستقیماً روی هم جمع نزنید.
