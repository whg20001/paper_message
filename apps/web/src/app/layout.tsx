import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "论文日报 · Paper Daily",
  description: "按期刊整理公开书目元数据、来源证据与 DOI 官方链接。",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
