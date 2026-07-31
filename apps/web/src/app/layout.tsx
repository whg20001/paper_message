import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "论文日报 · 系统状态",
  description: "论文日报平台基础设施状态页",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
