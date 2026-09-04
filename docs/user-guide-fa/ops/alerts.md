# مرکزِ هشدارها — Alerts (`/alerts`)

[← فهرست](../README.md) · گروه ناوبری: **Ops**

## این صفحه برای چیست؟

جریانِ هشدارهای بازار/سیستم (نه هشدارهای ریسکِ عملکرد — آن‌ها در [Performance](../trader/performance.md) هستند). سه موتورِ مستقل به همین یک جریان می‌ریزند.

## منبع داده و تازگی

- API: `GET /api/v1/alerts`، `GET /api/v1/trading/notifications` — Poll هر ۴ ثانیه.

## منابعِ هشدار (سه موتورِ مستقل)

| منبع | نمونه‌ی نوع | ارجاع کد |
|---|---|---|
| موتورِ اصلیِ بازار | `VOLATILITY_SPIKE`، `VOLUME_ANOMALY`، `BREAKOUT`/`BREAKDOWN`، `MOMENTUM_ACCELERATION`، `FUNDING_EXTREME`، `TREND_START` | `app/analytics/alerts.py::emit_alerts` |
| Activity | `ACTIVITY_ABOVE_THRESHOLD`، `ACTIVITY_ACCELERATION`، `ACTIVITY_BREAKOUT`، `VOLATILITY_EXPANSION`، `MULTI_TIMEFRAME_ACTIVITY_ALIGNMENT` | `app/trading/activity/events.py` |
| Flow | `VOLUME_EXPANSION`، `EXTREME_FUNDING`، `CAPITAL_FLOW_REVERSAL` | `app/trading/flow/events.py` |

## ⚠️ ناسازگاریِ شناخته‌شده: فیلترِ severity

فیلترِ صفحه چهار گزینه دارد: `ALL / CRITICAL / HIGH / WARNING / INFO`. اما هر سه موتورِ بالا فقط یکی از سه رشته‌ی `"high"`/`"medium"`/`"low"` را تولید می‌کنند — هرگز `"critical"`, `"warning"`, یا `"info"`. یعنی از این چهار دکمه، فقط `HIGH` واقعاً چیزی نشان می‌دهد؛ بقیه همیشه خالی خواهند بود. این یک ناسازگاریِ واقعیِ UI/بک‌اند است، نه یک محدودیتِ داده‌ای موقت.

## این صفحه چه چیزی را نشان نمی‌دهد

- هشدارهای ریسکِ حساب/عملکرد اینجا نیستند — به [Performance](../trader/performance.md) مراجعه کنید.

## صفحاتِ مرتبط

- **[Watchlists](watchlists.md)** — امتیازِ خبری/فعالیتِ مشابه، ولی محدود به نمادهای واچ‌لیست.
