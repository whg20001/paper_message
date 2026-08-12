import Link from "next/link";
import { ReactNode } from "react";

export function LegalPage({ children, eyebrow, title, intro }: { children: ReactNode; eyebrow: string; title: string; intro: string }) {
  return (
    <main className="legal-shell" id="main-content">
      <nav className="landing-nav"><Link className="brand-link" href="/">PAPER DAILY</Link><div><Link href="/privacy">隐私</Link><Link href="/sources">来源</Link><Link className="nav-cta" href="/login">登录</Link></div></nav>
      <header className="legal-hero"><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p className="lede">{intro}</p></header>
      <div className="legal-document">{children}</div>
      <footer><Link href="/">返回首页</Link><Link href="/corrections">提交纠错</Link><span>最后更新：2026-08-11</span></footer>
    </main>
  );
}

export function LegalSection({ children, index, title }: { children: ReactNode; index: string; title: string }) {
  return <section><span>{index}</span><div><h2>{title}</h2>{children}</div></section>;
}
