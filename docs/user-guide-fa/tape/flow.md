# هوشِ جریانِ سرمایه — Flow (`/flow`)

[← فهرست](../README.md) · گروه ناوبری: **Tape**

## این صفحه برای چیست؟

فرضیه‌سازیِ قانون‌محور درباره‌یِ «مشارکت و پوزیشن‌گیری» روی فیوچرزِ Ourbit — یعنی ترکیبِ قیمت/حجم/OI/فاندینگ/تیپ‌معاملات برای حدس زدنِ اینکه آیا سرمایه‌ی تازه وارد می‌شود، پوزیشن بسته می‌شود، یا کاور می‌شود. متنِ هشدارِ خودِ صفحه دقیق است: «Participation and positioning hypotheses… Not activity (تحرک). Not smart money. Score and confidence are separate. Liquidations and spot are not in this feed.» (`apps/web/app/flow/page.tsx`).

## منبع داده و تازگی

- API: `GET /api/v1/trading/flow` (اسکنر با `board`)، `/flow/{symbol}` (جزئیات)، `/flow/timeline/{symbol}`.
- محاسبه در `apps/api/app/trading/flow/score.py::score_flow`، فقط روی نمادهایی که حداقل ۱۶ کندلِ بسته دارند.
- هیچ داده‌ی نقدشوندگی (liquidations) یا اسپات در این فید نیست — این ادعای UI با کد تطابق دارد: مؤلفه‌های `liquidations` و `spot_futures` همیشه `NOT_SUPPORTED` هستند.

## جدولِ متریک‌ها

| فیلد | معنی و فرمول | ارجاع کد |
|---|---|---|
| **capitalFlowScore** | جمعِ وزنیِ ۱۰ مؤلفه (structure, volume, oi, order_flow, spot_futures, funding, liquidations, liquidity, multi_timeframe, multi_exchange) — فقط اگر وزنِ در‌دسترس ≥۰٫۳۵ باشد؛ وگرنه `null` (نه صفر). | `flow/score.py:144-165, 225` |
| ├─ structure | پایه ۵۰/۴۵/۵۵ بسته به روند (`ema_trend`)، سپس با تغییرِ قیمتِ کندلِ آخر (تا ±۴۰ واحد) تعدیل می‌شود. | خط ۸۴-۸۸ |
| ├─ volume | `RVOL` (همان `relative_volume` مشترکِ [واژه‌نامه](../glossary.md)) مقیاس‌شده به `min(100, RVOL/3×100)`. | خط ۹۰-۱۰۰ |
| ├─ oi | `oiChange×۴۰۰` حول ۵۰، فقط اگر دو اسنپ‌شاتِ متوالیِ OI موجود باشد. | خط ۱۰۲-۱۰۹ |
| ├─ order_flow (Tape) | نیازمندِ حداقل ۸ معامله‌ی اخیر؛ سهمِ خرید از کلِ حجمِ معاملات (`buy/(buy+sell)`)×۱۰۰. `deltaPct=(buy-sell)/total` هم برای تشخیصِ جهت استفاده می‌شود. | خط ۱۱۱-۱۱۵, ۲۶۴-۲۷۹ |
| ├─ funding | `min(100, |fundingRate|/۰٫۰۰۱۵×۸۰)` — نرخِ فاندینگِ افراطی، فارغ از علامت. | خط ۱۲۴-۱۳۲ |
| ├─ liquidity | اسپرد <۰٫۰۵٪ و عمقِ کتابِ سفارش موجود → ۸۰؛ فقط عمق موجود → ۴۰؛ وگرنه `UNAVAILABLE`. | خط ۱۳۴-۱۳۷ |
| **confidence** | `100 × min(1, mass/۰٫۸۵) × (۰٫۸۵ اگر OI موجود وگرنه ۰٫۶۵) × (۰٫۹ اگر Tape موجود وگرنه ۰٫۷۵)` — یعنی حتی با امتیازِ بالا، اگر OI/تیپ در‌دسترس نباشند، اطمینان پایین می‌آید. | خط ۱۶۹ |
| **priceOiHypothesis** | یکی از `NEW_POSITIONING_EXPANSION` / `INCREASING_POSITIONING_PRESSURE` / `POSSIBLE_SHORT_COVERING_OR_CLOSE` / `POSSIBLE_LONG_CLOSING_OR_LIQUIDATION` / `INCONCLUSIVE` — صرفاً از ترکیبِ علامتِ قیمت و علامتِ OI؛ **حدس، نه واقعیت**. | `_price_oi_hypothesis`, خط ۲۸۲-۲۹۱ |
| **flowState / flowBias** | ماشین‌حالتِ قانونی روی `(px_dir, oi_dir, cvd_dir, rvol, funding)` — مثلاً `BULLISH_EXPANSION`, `SHORT_COVERING_HYPOTHESIS`, `LEVERAGE_BUILDUP`, `CAPITULATION`, `FLOW_DIVERGENCE` (وقتی قیمت و تیپ ناسازگارند)، `EXTENDED_MOVE` (ریسکِ چیس بالا). | `_state`, خط ۲۹۴-۳۱۹؛ اورراید در ۱۸۷-۲۰۸ |
| **leveragePressure / leverageScore** | امتیازِ ۰-۱۰۰ از `min(40,|oiChange|×400) + min(40,|funding|/۰٫۰۰۱۵×۴۰) + (۱۵ اگر RVOL≥۲)` → باندِ `LOW/…/EXTREME`. این «فشارِ اهرمیِ برآوردی از رفتارِ بازار» است، **نه** سطحِ اهرمِ واقعیِ هیچ حسابی. | خط ۱۹۵-۲۰۳ |
| **chaseRisk** | `true` اگر `|تغییرِ قیمت|≥۲٪` و `RVOL≥۲` و فشارِ اهرمی HIGH/EXTREME — در این حالت `flowState` به `EXTENDED_MOVE` تغییر می‌کند و decision همیشه WAIT می‌شود. | خط ۲۰۵-۲۰۸ |
| **decision.{action, long, short, reason}** | تصمیمِ نهاییِ قانونی: کیفیتِ داده‌ی LOW → `REJECT`؛ chase/اهرمِ افراطی → `WAIT`؛ وگرنه بر اساسِ `flowBias`+`trend`+`state`. **`executesTrade` همیشه `false`** — این تابع هیچ معامله‌ای اجرا نمی‌کند. | `_decision`, خط ۳۲۲-۳۶۰ |
| **dataQuality** | `HIGH` (وزنِ در‌دسترس≥۰٫۷ و Tape و OI هر دو موجود)، `MEDIUM` (≥۰٫۴۵)، وگرنه `LOW`. | خط ۱۶۶-۱۶۸ |

## این صفحه چه چیزی را نشان نمی‌دهد

- بدونِ فیدِ نقدشوندگی، هیچ‌کدام از این فرضیه‌ها نمی‌تواند «کاور شدنِ short» را از «پوزیشنِ جدید» با قطعیت تفکیک کند — کدِ خودش این عدمِ قطعیت را در `negativeEvidence` ثبت می‌کند.
- تک‌صرافه (فقط Ourbit) — این جریانِ سرمایه‌ی کلِ بازار نیست.
- `executesTrade: false` همیشه — این صفحه هرگز معامله نمی‌زند.

## صفحاتِ مرتبط با نامِ مشابه اما فرمولِ متفاوت/یکسان

- **`relativeVolume`** با [Activity](activity.md) و [Vol Expansion](vol-expansion.md) **همان فرمول** (نوشنالِ دلاری از `compute_features()`) است — بدونِ اختلاف.
- **`oiChange`** در همه‌جای اپ همان `(oi_now-oi_prev)/oi_prev` است ([واژه‌نامه](../glossary.md#open-interest)) — یکسان.
- **[Funnel](../signals/funnel.md)** جدا از این صفحه است و به Flow متکی نیست؛ فقط از Activity/Vol Expansion تغذیه می‌شود.
