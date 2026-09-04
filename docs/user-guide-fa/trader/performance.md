# عملکردِ معامله‌گر — Performance (`/performance`)

[← فهرست](../README.md) · گروه ناوبری: **Trader**

## این صفحه برای چیست؟

تحلیلِ معاملاتِ **بسته‌شده** — یا از حسابِ واقعیِ Ourbit («LIVE ACCOUNT»، فقط خواندنی) یا از کتابِ شبیه‌سازیِ Paper («PAPER SIMULATION»). این دو منبع هرگز با هم ترکیب نمی‌شوند — دقیقاً یکی در هر لحظه نمایش داده می‌شود (کامنتِ کد: «One source per response — never a blend»).

## منبع داده و تازگی

- API: `GET /api/v1/trading/performance/{live|paper}` — Poll هر ۴۵ ثانیه برای LIVE، هر ۸ ثانیه برای PAPER.
- برچسبِ [SourceBanner](../glossary.md#data-source) دقیقاً منبع را مشخص می‌کند.
- بسیاری از فرمول‌ها مستقیماً از خودِ پاسخِ API می‌آید (فیلدِ `formulas`) — یعنی بک‌اند خودش فرمول‌ها را به‌صورتِ متن می‌فرستد؛ جدولِ زیر همان‌ها است.

## جدولِ متریک‌ها (تب Overview / PnL / Risk-Reward)

| فیلد | فرمولِ دقیق (از خودِ کد) | ارجاع کد |
|---|---|---|
| **netPnl** | `Σ (grossPnl − fees − funding)` روی معاملاتِ بسته | `performance/metrics.py::_formulas` |
| **roi** | `netPnl / initialCapital` | `metrics.py::core_metrics`, خط ۲۲۲ |
| **winRate** | `تعدادِ معاملاتِ برنده / کلِ معاملاتِ بسته` | خط ۱۸۷ |
| **profitFactor** | `Σ سودِ خالصِ برنده‌ها / |Σ ضررِ خالصِ بازنده‌ها|` | خط ۱۹۴-۱۹۶ |
| **expectancy** | `(winRate × میانگینِ سود) + (lossRate × میانگینِ ضرر)` (میانگینِ ضرر منفی) | خط ۱۹۸-۲۰۰ |
| **expectancyR** | همان فرمولِ بالا ولی به واحدِ R به‌جای دلار | خط ۲۰۱-۲۰۳ |
| **sharpe** | `(میانگینِ PnLِ هر معامله / انحرافِ‌معیار) × √۲۵۲` — تقریبِ معامله‌محور، نه روزانه | خط ۹۱-۹۸ |
| **sortino** | همان ولی مخرج فقط انحرافِ‌معیارِ معاملاتِ زیانده | خط ۱۰۱-۱۱۱ |
| **calmar** | `ROIِ خالص / حداکثر افت (Max Drawdown)` | خط ۲۰۸ |
| **drawdown.current / max** | `(اوج − سرمایه) / اوج`، روی سریِ سرمایه پس از هر معامله‌ی بسته | `drawdown_stats`, خط ۶۳-۸۸ |
| **recoveryFactor** | `PnLِ خالص / (حداکثرِ افت × سرمایه‌ی اولیه)` | خط ۷۹ |
| **plannedRr** | `|تیک‌پرافیت − ورود| / |ورود − استاپ|` | `performance/rr.py::formulas` |
| **realizedR** | `حرکتِ قیمتیِ علامت‌دار ÷ فاصله‌ی استاپ` — یعنی نتیجه‌ی واقعیِ معامله به واحدِ «چند برابرِ ریسکِ اولیه» | همان‌جا |
| **captureEfficiency** | `realizedR / maxFavorableR` (فقط برای معاملاتِ برنده با MFE مثبت) | همان‌جا |
| **cutWinnersEarlyCount** | معاملاتی که برنده بودند، MFE≥1.5R داشتند، ولی خروجِ نهایی کمتر از نصفِ MFE بود | `rr.py:53-61` |
| **holdLosersBeyondRiskCount** | معاملاتِ بازنده‌ای که MAE≥1.2R داشتند (یعنی دیرتر از حدِ منطقی نگه داشته شدند) | `rr.py:62-68` |

## تب Behavior

الگوهای رفتاریِ **قانونی و خنثی** — نه تشخیصِ روان‌شناختی (متنِ خودِ صفحه: «Neutral heuristics — not psychological diagnoses»).

## تب Scorecard

امتیازِ ۰-۱۰۰ با دسته‌بندی‌های قابل‌توضیح — «not an opaque AI score» (متنِ خودِ صفحه).

## تب Trades

هر ردیف یک معامله‌ی بسته با `entryPrice/exitPrice/leverage/plannedRr/netPnl/realizedR/maxFavorableR/maxAdverseR/durationSec/tradeQualityScore`. کلیک روی هر ردیف جزئیاتِ کامل و لینک به نمودار را باز می‌کند.

## این صفحه چه چیزی را نشان نمی‌دهد

- «Period buttons» روی نمودارِ equity فقط نقاط را فیلتر می‌کنند، PnL را از نو محاسبه نمی‌کنند (متنِ خودِ صفحه).
- برای معاملاتِ **LIVE**، سری‌ِ equityِ تاریخیِ واقعی وجود ندارد — به همین دلیل در صفحه‌ی [Positions/Account](../trader/positions.md) بخشِ Capital-at-risk از یک equityِ **بازسازی‌شده (backsolved)** استفاده می‌کند، نه یک API تاریخیِ واقعی. جزئیات در سندِ آن صفحه.
- Sharpe/Sortino اینجا معامله‌محور هستند (نه بازه‌ی روزانه)، بنابراین قابلِ مقایسه‌ی مستقیم با Sharpe/Sortino بک‌تست (که روی بازده‌ی هر کندل محاسبه می‌شود — سندِ [Backtests](../signals/backtests.md)) نیستند.

## صفحاتِ مرتبط با نامِ مشابه اما فرمولِ متفاوت/یکسان

- **`realizedR`/`maxFavorableR`/`maxAdverseR`** با فرمولِ همینجا در [Portfolio (Paper)](portfolio.md) و در جزئیاتِ [Signals](../signals/signals.md) هم استفاده می‌شود (همان تابعِ پایه‌ی `r_multiple`) — یکسان.
- **`sharpe`/`sortino`** در [Backtests](../signals/backtests.md) روی بازده‌ی هر کندل محاسبه می‌شود، نه هر معامله — فرمولِ ساختاری یکسان (میانگین/انحرافِ‌معیار×ریشه‌ی دوره) ولی واحدِ نمونه‌گیری متفاوت.
- **`drawdown`** اینجا از سریِ equityِ معاملاتِ بسته می‌آید؛ در [Portfolio](portfolio.md) از mark-to-marketِ لحظه‌ایِ کتابِ Paper می‌آید — هر دو همان فرمولِ `(peak-equity)/peak` را دارند ولی روی سری‌های متفاوت.
