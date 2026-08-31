import "./globals.css";
import type { Metadata } from "next";
import { AppHeader } from "@/lib/ui/AppHeader";

export const metadata: Metadata = {
  title: "Ourbit Intelligence",
  description: "Futures market intelligence for Ourbit perpetual contracts",
};

/** Default is DESIGN.md dark. Persist light preference only. */
const THEME_BOOT = `(function(){try{if(localStorage.getItem("ourbit-theme")==="light")document.documentElement.setAttribute("data-theme","light")}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600&display=swap"
          rel="stylesheet"
        />
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </head>
      <body>
        <a className="skip-link" href="#main">
          Skip to content
        </a>
        <div className="shell">
          <AppHeader />
          <div id="main">{children}</div>
        </div>
      </body>
    </html>
  );
}
