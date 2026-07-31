import Link from "next/link";

import { SystemStatus } from "@/components/system-status";

export default function Home() {
  return (
    <main className="page-shell">
      <nav className="landing-nav">
        <span className="brand-link">PAPER DAILY</span>
        <div><Link href="/login">登录</Link><Link className="nav-cta" href="/register">创建账户</Link></div>
      </nav>
      <section className="hero phase-one-hero">
        <p className="eyebrow">PAPER DAILY · PHASE 01</p>
        <h1>论文日报基础设施</h1>
        <p className="lede">从可信来源整理你关注期刊的公开书目记录。只呈现标题、作者、日期、来源证据与 DOI 官方链接。</p>
        <div className="hero-actions">
          <Link className="primary-link large" href="/subscriptions">进入期刊观察台</Link>
          <Link className="secondary-link large" href="/register">开始使用</Link>
        </div>
      </section>

      <section className="principle-grid" aria-label="产品原则">
        <article><span>01</span><h2>公开元数据</h2><p>不采集摘要、正文、图表或 PDF。</p></article>
        <article><span>02</span><h2>来源可追溯</h2><p>保存检索时间与来源记录标识。</p></article>
        <article><span>03</span><h2>官方链接优先</h2><p>通过 DOI 官方入口访问出版页面。</p></article>
      </section>

      <section className="system-section" aria-labelledby="system-heading">
        <div className="section-heading">
          <div><p className="eyebrow">SYSTEM CHECK</p><h2 id="system-heading">服务状态</h2></div>
          <span className="phase-badge">Crossref vertical</span>
        </div>
        <SystemStatus />
      </section>

      <footer><span>公开书目元数据</span><span>可追溯来源</span><span>官方链接优先</span></footer>
    </main>
  );
}
