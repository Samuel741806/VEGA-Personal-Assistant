import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VEGA — Bilingual AI Assistant",
  description:
    "VEGA is a calm bilingual English–Tamil personal AI agent with voice, memory, task planning, live weather, web research, screen vision and safe app control.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <div className="relative z-10">{children}</div>
      </body>
    </html>
  );
}
