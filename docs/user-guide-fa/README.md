# راهنمای کاربریِ Ourbit Intelligence (فارسی)

این راهنما هر صفحه‌ی اپ را توضیح می‌دهد: هدفِ صفحه، منبعِ داده، فرمولِ دقیقِ هر متریک (ردیابی‌شده تا کدِ واقعی، نه حدس از رویِ نام)، محدودیت‌ها، و ارجاعِ متقابل به صفحاتی که نامِ مشابهی با فرمولِ متفاوت دارند.

⚠️ **قبل از هرچیز بخوانید:** [واژه‌نامه](glossary.md) — به‌خصوص بخشِ [«نسبتِ نوسان — دو فرمولِ کاملاً متفاوت زیرِ یک نامِ مشترک»](glossary.md#volatility-ratio-collision)، چون این دقیقاً همان موردی است که باعثِ ساختِ این راهنما شد.

> هیچ صفحه‌ای در این اپ توصیه‌ی خرید/فروش نیست. همه‌جا در کد و UI این هشدار تکرار شده است.

---

## Markets

| صفحه | مسیر | خلاصه |
|---|---|---|
| [نمایِ کلی (Overview)](markets/dashboard.md) | `/dashboard` | خلاصه‌ی وضعیتِ بازار + سشن + equityِ Paper |
| [بازارها (Markets)](markets/markets.md) | `/markets` | رتبه‌بندیِ کاملِ جهانِ نمادها (۸ زیرامتیاز) |
| [نقشه‌ی بازار (Map)](markets/markets-map.md) | `/markets` (دکمه‌ی Map) | Treemap: اندازه=حجمِ دلاری، رنگ=فعالیت/تغییر/حجمِ نسبی |
| [اسکنر (Scanner)](markets/scanner.md) | `/scanner` | همان رتبه‌بندی + قدرتِ سیگنالِ فعال |
| [نمودار (Chart)](markets/chart.md) | `/chart` | نمودارِ قیمت با اورلیِ سیگنال/Vol Expansion |
| [جزئیاتِ نماد (Symbol Detail)](markets/symbol-detail.md) | `/symbol/[symbol]` | دیدِ تک‌نمادِ موتورِ اصلیِ امتیازدهی + کتابِ سفارش |

## Trader

| صفحه | مسیر | خلاصه |
|---|---|---|
| [عملکرد (Performance)](trader/performance.md) | `/performance` | تحلیلِ معاملاتِ بسته‌شده — LIVE یا PAPER |
| [کیفِ Paper (Paper)](trader/portfolio.md) | `/portfolio` | وضعیتِ زنده‌ی کتابِ شبیه‌سازی |
| [پوزیشن‌ها (Positions)](trader/positions.md) | `/positions`, `/account` | اسنپ‌شاتِ فقط‌خواندنیِ حسابِ واقعیِ Ourbit + Capital-at-risk |
| [سفارش‌ها (Orders)](trader/orders.md) | `/orders` | سفارش/تاریخچه/معاملاتِ خامِ حسابِ واقعی |
| [فاندینگ (Funding)](trader/funding.md) | `/funding` | نرخِ فاندینگِ عمومیِ یک نماد |

## Signals

| صفحه | مسیر | خلاصه |
|---|---|---|
| [سیگنال‌ها (Signals)](signals/signals.md) | `/signals`, `/signals/[id]` | فهرستِ زنده‌ی سیگنال‌ها + جزئیاتِ کامل |
| [قیف (Funnel)](signals/funnel.md) | `/funnel` | ۵ مرحله: چرا هر نماد ماند یا حذف شد |
| [استراتژی‌ها (Strategies)](signals/strategies.md) | `/strategies`, `/strategies/[id]` | کاتالوگِ استراتژی‌ها + سلامتِ هرکدام |
| [کشف الگو (Discovery)](signals/discovery.md) | `/discovery` | اجرایِ پژوهشیِ `pattern_discovery.py` از UI + Promoteِ تکی به Strategies |
| [بک‌تست‌ها (Backtests)](signals/backtests.md) | `/backtests`, `/backtests/[id]` | اجرایِ استراتژی روی داده‌ی تاریخی |
| [بازپخش (Replay)](signals/replay.md) | `/replay` | قدم‌زدنِ کندل‌به‌کندلِ تاریخی با کدِ زنده |
| [پژوهش (Research)](signals/research.md) | `/research`, `/research/analogues`, `/research/events` | آمارِ «بعدِ یک شرط چه شد» روی تاریخچه |

## Tape

| صفحه | مسیر | خلاصه |
|---|---|---|
| [تحرک (Activity)](tape/activity.md) | `/activity` | شدتِ کندلِ فعلی نسبت به تاریخچه‌ی خودِ نماد |
| [جریانِ سرمایه (Flow)](tape/flow.md) | `/flow` | فرضیه‌ی قانونیِ پوزیشن‌گیری از قیمت/حجم/OI/فاندینگ |
| [Vol Expansion](tape/vol-expansion.md) | `/vol-expansion`, `/vol-expansion/[symbol]` | تغییرِ رژیمِ نوسانِ مطلق نسبت به بیس‌لاینِ ۷روزه |
| [اهرم (Leverage)](tape/leverage.md) | `/leverage` | کاتالوگِ سقفِ اهرمِ صرافی به‌ازای هر نماد |
| [اخبار (News)](tape/news.md) | `/news` | زمینه‌ی خبریِ قانون‌محور (بدونِ LLM) |
| [نشست‌ها (Sessions)](tape/sessions.md) | `/sessions` | نشست‌های آسیا/لندن/نیویورک + هم‌پوشانی |

## Ops

| صفحه | مسیر | خلاصه |
|---|---|---|
| [هشدارها (Alerts)](ops/alerts.md) | `/alerts` | جریانِ هشدارهای بازار/سیستم از ۳ موتورِ مستقل |
| [آنالیتیکس (Analytics)](ops/analytics.md) | `/analytics` | همان Markets، مرتب‌شده بر اساسِ anomaly |
| [واچ‌لیست‌ها (Watchlists)](ops/watchlists.md) | `/watchlists` | لیستِ شخصی + امتیازِ Activity/News |
| [هوشِ مصنوعی (AI)](ops/ai.md) | `/ai` | لایه‌ی جانبیِ LLM — هرگز در مسیرِ اصلیِ سیگنال نیست |
| [آنلاین (Online)](ops/online.md) | `/online` | سیاستِ فچِ داده (نه یک ویژگیِ معاملاتی) |
| [تنظیمات (Settings)](ops/settings.md) | `/settings` | وزنِ زیرامتیازهای موتورِ اصلیِ بازار |
| [آمار (Stats)](ops/system.md) | `/system` | سلامتِ زیرساخت (Redis/DB/میزبان/ترافیک) |
| [نشست (Session)](ops/login.md) | `/login` | فرمِ ورود — بدونِ محاسبه‌ی تحلیلی |

---

## [واژه‌نامه](glossary.md)

مفاهیمِ مشترک: منبعِ داده (Live/Paper/Backtest/Market)، Freshness، Coverage، Relative Volume، نسبتِ نوسان (دو فرمولِ متفاوت)، Open Interest، Funding، انواعِ امتیاز، R:R/MFE/MAE.

---

## روشِ ساختِ این راهنما

هر ادعای این راهنما از رویِ خودِ کدِ فعلی ردیابی شده — نه از رویِ نامِ فیلد یا حدس. برایِ ۵ صفحه‌ی پرریسک‌ترین (Vol Expansion، Activity، Flow، Funnel، Performance) ارجاعِ دقیقِ `file:line` در متنِ سند آمده تا قابلِ راستی‌آزماییِ مستقیم باشد. برایِ صفحاتِ باقی‌مانده، فرمول‌ها همچنان از کدِ واقعی گرفته شده‌اند، با ارجاعِ ماژول/تابع (بدونِ شماره‌خطِ همیشگی).

موارد یافت‌شده که **قابلِ ردیابی نبودند یا با کد ناسازگار بودند**، به‌جای حدس، صریحاً در همان سندِ صفحه علامت‌گذاری شده‌اند (مثلاً: ستونِ Signal در Analytics همیشه خالی است؛ فیلترِ severityِ صفحه‌ی Alerts با خروجیِ واقعیِ بک‌اند ناسازگار است؛ پیش‌فرضِ نمادِ صفحه‌ی Funding احتمالاً تایپو دارد).
