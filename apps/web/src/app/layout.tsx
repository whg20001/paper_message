import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "论文日报 · Paper Daily",
  description: "按期刊与研究领域筛选公开书目元数据，生成可解释的每日论文快照。",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>
        <a className="skip-link" href="#main-content">跳到主要内容</a>
        {children}
      </body>
    </html>
  );
}
