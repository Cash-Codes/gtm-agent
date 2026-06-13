import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "GTM Agent",
  description: "Research a company and draft a personalized outbound email.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
