import { SystemStatus } from "@/components/system-status";

export default function Home() {
  return (
    <main className="page-shell">
      <section className="hero">
        <p className="eyebrow">PAPER DAILY · PHASE 00</p>
        <h1>论文日报基础设施</h1>
        <p className="lede">
          当前页面仅验证 Web、API、PostgreSQL、Redis 与异步任务底座，不采集或展示论文摘要、正文及 PDF。
        </p>
      </section>

      <section className="system-section" aria-labelledby="system-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">SYSTEM CHECK</p>
            <h2 id="system-heading">服务状态</h2>
          </div>
          <span className="phase-badge">Foundation</span>
        </div>
        <SystemStatus />
      </section>

      <footer>
        <span>公开书目元数据</span>
        <span>可追溯来源</span>
        <span>官方链接优先</span>
      </footer>
    </main>
  );
}
