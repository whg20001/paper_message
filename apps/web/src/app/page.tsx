import Link from "next/link";

import { SystemStatus } from "@/components/system-status";

export default function Home() {
  return (
    <main className="page-shell" id="main-content">
      <nav className="landing-nav">
        <span className="brand-link">PAPER DAILY</span>
        <div><Link href="/login">登录</Link><Link className="nav-cta" href="/register">创建账户</Link></div>
      </nav>
      <section className="hero phase-one-hero">
        <p className="eyebrow">PAPER DAILY · PHASE 02</p>
        <h1>按期刊，读真正相关的论文。</h1>
        <p className="lede">确认期刊、选择研究领域和标签，先预览匹配结果，再保存为按本地日期物化的论文日报。</p>
        <div className="hero-actions">
          <Link className="primary-link large" href="/feeds">打开今日日报</Link>
          <Link className="secondary-link large" href="/register">开始使用</Link>
        </div>
      </section>

      <section className="principle-grid" aria-label="产品原则">
        <article><span>01</span><h2>公开元数据</h2><p>不采集摘要、正文、图表或 PDF。</p></article>
        <article><span>02</span><h2>匹配可解释</h2><p>展示标题、来源标签与领域层级的命中理由。</p></article>
        <article><span>03</span><h2>来源可追溯</h2><p>通过 DOI 或 OpenAlex 官方记录核验公开书目。</p></article>
      </section>

      <section className="system-section" aria-labelledby="system-heading">
        <div className="section-heading">
          <div><p className="eyebrow">SYSTEM CHECK</p><h2 id="system-heading">服务状态</h2></div>
          <span className="phase-badge">Matching feeds</span>
        </div>
        <SystemStatus />
      </section>

      <footer><span>公开书目元数据</span><Link href="/sources">来源说明</Link><Link href="/privacy">隐私说明</Link><Link href="/corrections">提交纠错</Link></footer>
    </main>
  );
}
