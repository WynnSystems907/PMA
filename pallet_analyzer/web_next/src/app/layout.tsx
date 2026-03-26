import type { Metadata } from "next";

import "@/app/globals.css";

export const metadata: Metadata = {
  title: "Pallet Manifest Analyzer",
  description: "Pallet Manifest Analyzer by Wynn Systems"
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
