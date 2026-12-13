import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "JebiCloudOps | Cloud-native developer platform", template: "%s | JebiCloudOps" },
  description: "A developer workspace for projects, deployments, and infrastructure.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" suppressHydrationWarning><body>{children}</body></html>;
}
