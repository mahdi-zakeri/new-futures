# کیفِ Paper — Portfolio (`/portfolio`)

[← فهرست](../README.md) · گروه ناوبری: **Trader** (در ناوبری با نامِ «Paper»)

## این صفحه برای چیست؟

وضعیتِ زنده‌ی کتابِ معاملاتِ شبیه‌سازی‌شده (Paper) — پوزیشن‌های باز/بسته، equity، drawdown. **این حسابِ واقعیِ Ourbit نیست.**

## منبع داده و تازگی

- API: `GET /api/v1/trading/paper` (هر ۵ ثانیه)، `GET /api/v1/trading/compare` (همان بازه، برای مقایسه با بک‌تست‌ها).
- منبع: [PAPER SIMULATION](../glossary.md#data-source) — «Simulated fills on the standing paper book. Not real Ourbit PnL, fees, or execution.»

## جدولِ متریک‌ها

| فیلد | معنی و فرمول | ارجاع کد |
|---|---|---|
| **equity** | `balance + جمعِ mark-to-marketِ پوزیشن‌های باز` — روی هر درخواست از نو محاسبه می‌شود (mark به آخرین قیمت). | `app/trading/paper.py::_refresh` |
| **drawdown** | `(اوج − equity) / اوج` | همان‌جا |
| **openCount** | تعدادِ پوزیشن‌های باز | همان‌جا |
| **leverage** (روی هر پوزیشن) | ⚠️ در مسیرِ واقعیِ اجرای زنده (`lifecycle_run.py`)، تابعِ بازکردنِ پوزیشن **بدونِ آرگومانِ leverage** صدا زده می‌شود — یعنی هر پوزیشنِ Paperِ باز‌شده به‌صورتِ ارگانیک، پیش‌فرضِ `leverage=1.0` می‌گیرد؛ فقط مسیرِ Replay مقدارِ صریح می‌دهد. یعنی ستونِ «Lev» برای پوزیشن‌های واقعیِ این صفحه معمولاً همیشه ۱x است. | `paper.py::on_signal`، فراخوانی از `lifecycle_run.py:101` |
| **maxFavorableR / maxAdverseR** | همان فرمولِ [واژه‌نامه](../glossary.md#rr-mfe-mae) (`r_multiple`) — به‌روزرسانیِ لحظه‌ای طیِ عمرِ پوزیشن. | `lifecycle_outcomes.py::update_excursions` |
| **compare.paper / compare.backtests[]** | مقایسه‌ی خام — Paperِ فعلی در برابرِ تا ۸ اجرای بک‌تستِ ذخیره‌شده؛ **هیچ PnLِ ترکیبی محاسبه نمی‌شود** («Two independent series. Neither is live Ourbit. No combined PnL.» — متنِ خودِ صفحه). | `apps/api/app/api/trading.py:1437-1467` |

## این صفحه چه چیزی را نشان نمی‌دهد

- کارمزدِ واقعیِ صرافی یا اسلیپیجِ واقعی در اینجا نیست — همه‌چیز شبیه‌سازی‌شده است.
- اگر انتظارِ دیدنِ اهرمِ بالاتر از ۱x دارید و نمی‌بینید، به دلیلِ بالا (پیش‌فرضِ کدِ اجرای زنده) طبیعی است، باگِ نمایشی نیست.

## صفحاتِ مرتبط

- **[Performance](performance.md)** — همان کتابِ Paper را با تحلیلِ عمیق‌تر (win rate، expectancy، اسکورکارت) نشان می‌دهد؛ سربرگِ «PAPER SIMULATION» آنجا را انتخاب کنید.
- **[Positions](positions.md)** — همینِ صفحه نیست؛ آن یکی حسابِ **واقعیِ** Ourbit است.
- **[Backtests](../signals/backtests.md)** — منبعِ ردیف‌های `compare.backtests[]`.
