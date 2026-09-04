# سیگنال‌ها — Signals (`/signals`, `/signals/[id]`)

[← فهرست](../README.md) · گروه ناوبری: **Signals**

## این صفحه برای چیست؟

فهرستِ زنده‌ی سیگنال‌های تولیدشده توسطِ موتورِ استراتژی‌ها، به‌همراهِ وضعیت (منتظرِ ورود / پرشده / نامعتبرشده) و جزئیاتِ کاملِ هر سیگنال. متنِ صریحِ خودِ صفحه: «Confidence is rule-condition strength / 100, not a probability of profit. WAITING_ENTRY = valid, unfilled. TRIGGERED/ACTIVE = fill / open paper position.»

## منبع داده و تازگی

- API: `GET /api/v1/trading/signals` (لیست، Poll هر ۴ ثانیه)، `GET /api/v1/trading/signals/{id}` (جزئیات، Poll هر ۴ ثانیه).
- سیگنال‌ها به‌صورتِ **زنده و پیوسته** توسطِ workerِ ingest بازتولید می‌شوند (تقریباً هر ۲ ثانیه در پس‌زمینه): `evaluate_universe → build_snapshot → evaluate_all (موتورِ استراتژی‌ها) → build_signal (هندسه‌ی ریسک + گیتِ ریسک) → merge_signals`.

## جدولِ متریک‌ها

| فیلد | معنی و فرمول | ارجاع کد |
|---|---|---|
| **confidenceScore** | ⚠️ **فرمول به‌ازای هر استراتژی فرق می‌کند:** برایِ `momentum_breakout_long`/`momentum_breakdown_short`/`mean_reversion`/استراتژیِ سفارشی → میانگینِ سادهٔ ۰/۱ (یا وزن‌های جزئی) روی ~۶-۷ شرط. برایِ `mtf_trend_continuation` → جمعِ وزنیِ ۶ گروه (ترند۲۵، ساختار۲۵، حجم۱۵، مومنتوم۱۵، میکرواستراکچر۱۰، کانتکست۱۰) ضربدرِ کسرِ برآورده‌شده‌ی هرکدام، که با `ruleScore` یکی است. | `app/trading/strategies.py` (هر استراتژی جدا) |
| **entry / stopLoss / takeProfit / riskReward** | اگر استراتژی استاپِ ساختاری بدهد (فقط `mtf_trend_continuation`) → از آن استاپ محاسبه می‌شود؛ وگرنه بر مبنایِ ATR: `stop = entry ∓ ضریب×ATR`، `target = max(min_R:R×risk, ضریب×ATR)`. | `app/trading/risk.py::geometry / geometry_from_stop` |
| **status** | `CREATED`→ ورودِ منتظر؛ `INVALIDATED`؛ یا `CANDIDATE` (نزدیک بود پاس شود ولی از گیتِ ریسک رد نشد — قوانینِ نقدشوندگی/اسپرد/exposure/drawdown/کول‌داون/نشست). | `app/trading/signals.py::build_signal`, گیت در `risk.py::validate` |
| **RULE_VALIDATION_SCORE** (`monitor.ruleScore`، فقط صفحه‌ی جزئیات) | ⚠️ **همنام با `ruleScore` بالا ولی محاسبه‌ای کاملاً متفاوت** — یک بازبینیِ زنده و پیوسته: نرخِ برآورده‌شدنِ ۶ قانونِ سخت + ۲ قانونِ نرم، با کاهشِ زمانی (هرچه سیگنال بدونِ پرشدن قدیمی‌تر شود، امتیاز افت می‌کند). | `app/trading/lifecycle_validate.py::evaluate_rules` |
| **entrySlippagePct / entryQualityScore** | `(قیمتِ واقعیِ پُر − قیمتِ موردانتظار) / موردانتظار`؛ کیفیت = `100 − |اسلیپیج|×20000`. | `app/trading/lifecycle.py::apply_signal` |
| **outcome.finalR / maxFavorableR / maxAdverseR / exitEfficiency** | همان `r_multiple` مشترکِ [واژه‌نامه](../glossary.md) — «حرکتِ قیمتیِ علامت‌دار ÷ فاصله‌ی استاپ»، دنبال‌شده طیِ عمرِ معامله. | `app/trading/lifecycle_hits.py`, `lifecycle_outcomes.py` |
| **aiContext.aiConfidence / newsConfidence** | ⚠️ اینها **از موتورِ قوانین نمی‌آیند** — گزارشِ خامِ مدلِ LLM/پایپ‌لاینِ خبر است، یک محورِ کاملاً جدا. تصمیمِ نهاییِ CONFIRMED/CONFLICT/WATCH از تابعِ قطعیِ `decide()` می‌آید که ورودی‌های قانونی+LLM+خبر را ترکیب می‌کند، ولی **این ترکیب هرگز `status`/`confidenceScore`ِ اصلیِ سیگنال را عوض نمی‌کند** — مگر با یک گیتِ اختیاریِ ورودِ جدید (`ai_conflict_blocks_new_entries`). | `app/ai/policy.py::decide` |

## این صفحه چه چیزی را نشان نمی‌دهد

- `confidenceScore` احتمالِ سود نیست — «قدرتِ شرایطِ برآورده‌شده از ۱۰۰» است.
- برای استراتژی‌های غیر از `mtf_trend_continuation`، بخشِ «Layer conditions»/`groupScores` همیشه خالی است — این یک باگ نیست؛ فقط آن استراتژی‌ها این ساختار را ندارند.

## صفحاتِ مرتبط با نامِ مشابه اما فرمولِ متفاوت

- **`ruleScore`** (زمانِ ساخت) در برابرِ **`RULE_VALIDATION_SCORE`/`monitor.ruleScore`** (بازبینیِ بعدی) — دو محاسبه‌ی جدا با همین صفحه، توضیحِ کامل بالا.
- **[Funnel](funnel.md)** Stage 5 از همان `evaluate_all()` استفاده می‌کند اما نتیجه را ذخیره/سیگنال نمی‌کند — صرفاً یک ارزیابیِ آنیِ نمایشی است.
- **[Strategies](strategies.md)** — کاتالوگِ خودِ استراتژی‌ها و سلامتِ هرکدام.
