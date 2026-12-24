import "./globals.css";
import type { Metadata } from "next";
export const metadata: Metadata = { title: "Job Tracker", description: "Track jobs, applications and pipeline status." };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
