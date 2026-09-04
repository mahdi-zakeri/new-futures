# هوشِ مصنوعیِ کناری — AI (`/ai`)

[← فهرست](../README.md) · گروه ناوبری: **Ops**

## این صفحه برای چیست؟

پایشِ لایه‌ی جانبیِ LLM (بودجه، صف، سلامتِ ارائه‌دهنده) و سیگنال‌های برچسب‌خورده‌شده توسطِ آن — «Side-car analysis on top of the rule engine. Labels are confirmation/contradiction/news — never a buy order» (متنِ صفحه).

## ✅ تأییدشده در کد: این لایه هرگز در مسیرِ اصلیِ امتیازدهی/سیگنال نیست

جست‌وجو در کلِ کدِ `app/trading/*.py` نشان می‌دهد تنها ۳ نقطه‌ی اتصالِ AI به مسیرِ معاملاتی وجود دارد:
1. `app.ai.gate.should_block_entry` — یک گیتِ **اختیاری** (فقط با تنظیمِ `ai_conflict_blocks_new_entries`) که می‌تواند ورودِ سیگنالِ جدید را متوقف کند.
2. `app.ai.runtime.on_new_signals` — فقط یک صف برای کارهای async بعد از ساختِ سیگنال، **بدونِ تغییرِ خودِ سیگنال**.
3. `strategies.py`/`risk.py`/`signals.py` — **هیچ importِ AI ندارند.**

## منبع داده و تازگی

- API: `/ai/status`, `/ai/news`, `/ai/events`, `/ai/signals`, `/ai/cost` — Poll هر ۶ ثانیه.

## جدولِ متریک‌ها

| فیلد | فرمول | ارجاع کد |
|---|---|---|
| **spendToday / budgetUsd** | جمعِ هزینه‌ی هر فراخوانی (جدولِ دلار-به-ازای-میلیون‌توکن)، ریست‌شونده به‌وقتِ UTC. | `app/ai/budget.py` |
| **قانونِ حذفِ صف** | وظایفِ اولویتِ P3/P4 وقتی عمقِ صف≥۴۰ حذف می‌شوند؛ بودجه در `spend≥max` وظایفِ غیرِبحرانی و در `spend≥۱٫۲۵×max` حتی وظایفِ بحرانی را هم مسدود می‌کند. | `app/ai/queue.py`, `budget.py::allow` |
| **aiContext.status** (Policy) | یکی از `CONFIRMED/CONFLICT/WATCH/NEWS_ALERT/AI_UNCONFIRMED` — از تابعِ قطعیِ `decide()`؛ «The LLM never sets signal status» (کامنتِ صریحِ کد). | `app/ai/policy.py::decide` |

## این صفحه چه چیزی را نشان نمی‌دهد

- هیچ عددی اینجا امتیازِ اصلیِ سیگنال/فرصت را تغییر نمی‌دهد.

## صفحاتِ مرتبط

- **[Signals](../signals/signals.md)** — سیگنال‌هایی که این صفحه رویشان برچسب می‌زند.
- **[News](../tape/news.md)** — موتورِ قانونیِ خبر که ورودیِ این لایه است.
