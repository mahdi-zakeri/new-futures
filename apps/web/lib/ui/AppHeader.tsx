"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const GROUPS: { label: string; items: [string, string][] }[] = [
  {
    label: "Markets",
    items: [
      ["/dashboard", "Overview"],
      ["/markets", "Markets"],
      ["/scanner", "Scanner"],
      ["/chart", "Chart"],
      ["/candle-drill", "Candle Drill"],
    ],
  },
  {
    label: "Trader",
    items: [
      ["/performance", "Performance"],
      ["/portfolio", "Paper"],
      ["/positions", "Positions"],
      ["/orders", "Orders"],
      ["/funding", "Funding"],
    ],
  },
  {
    label: "Signals",
    items: [
      ["/signals", "Signals"],
      ["/funnel", "Funnel"],
      ["/strategies", "Strategies"],
      ["/discovery", "Discovery"],
      ["/backtests", "Backtests"],
      ["/replay", "Replay"],
      ["/research", "Research"],
    ],
  },
  {
    label: "Tape",
    items: [
      ["/market", "Market"],
      ["/leverage", "Leverage"],
      ["/news", "News"],
      ["/sessions", "Sessions"],
    ],
  },
  {
    label: "Ops",
    items: [
      ["/alerts", "Alerts"],
      ["/analytics", "Analytics"],
      ["/watchlists", "Watchlists"],
      ["/ai", "AI"],
      ["/ai/test", "AI Test Lab"],
      ["/online", "Online"],
      ["/settings", "Settings"],
      ["/system", "Stats"],
      ["/login", "Session"],
    ],
  },
];

function active(pathname: string, href: string) {
  if (href === "/dashboard") return pathname === "/" || pathname === "/dashboard";
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppHeader() {
  const pathname = usePathname() || "/";
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [menu, setMenu] = useState(false);

  useEffect(() => {
    const t = document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
    setTheme(t);
  }, []);

  useEffect(() => {
    setMenu(false);
  }, [pathname]);

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    if (next === "light") document.documentElement.setAttribute("data-theme", "light");
    else document.documentElement.removeAttribute("data-theme");
    try {
      localStorage.setItem("ourbit-theme", next);
    } catch {
      /* ignore */
    }
  }

  return (
    <header className="top">
      <div className="brand">
        <Link href="/dashboard">
          <b>Ourbit Intel</b>
        </Link>
        <div>futures analytics</div>
      </div>
      <button
        type="button"
        className="nav-menu-btn"
        aria-expanded={menu}
        aria-controls="app-nav"
        onClick={() => setMenu((v) => !v)}
      >
        {menu ? "Close" : "Menu"}
      </button>
      <div className={`nav-groups${menu ? " open" : ""}`} id="app-nav">
        {GROUPS.map((g) => (
          <div className="nav-group" key={g.label}>
            <div className="nav-group-label">{g.label}</div>
            <nav className="nav" aria-label={g.label}>
              {g.items.map(([href, label]) => (
                <Link key={href} href={href} className={active(pathname, href) ? "active" : undefined}>
                  {label}
                </Link>
              ))}
            </nav>
          </div>
        ))}
      </div>
      <button
        type="button"
        className="theme-toggle"
        onClick={toggleTheme}
        aria-pressed={theme === "light"}
        aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
      >
        {theme === "light" ? "Dark" : "Light"}
      </button>
    </header>
  );
}
