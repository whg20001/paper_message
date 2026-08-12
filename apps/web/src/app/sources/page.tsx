import { LegalPage, LegalSection } from "@/components/legal/legal-page";
import { ArxivAttribution } from "@/components/sources/arxiv-attribution";

export default function SourcesPage() {
  return (
    <LegalPage eyebrow="SOURCES / PROVENANCE" title="平台协作在后台，来源证据留在每条记录上。" intro="普通用户选择期刊或研究方向，而不是数据平台。系统只使用官方 API 或 OAI 接口处理公开书目元数据。">
      <LegalSection index="01" title="Crossref"><p>用于期刊、DOI、作者和发表日期等公开书目字段。请求遵循 polite-pool contact、响应头 pacing、单连接和固定更新时间窗口。</p></LegalSection>
      <LegalSection index="02" title="OpenAlex"><p>用于公开 Topic、来源身份和辅助书目证据。免费层同步使用有界 bootstrap、日期 overlap 和周期性 recent rescan，不声称拥有完整变更流。</p></LegalSection>
      <LegalSection index="03" title="arXiv"><p>用于独立预印本发现、版本和分类。产品分类使用例如 cs.DL；transport SetSpec 只在 Adapter 内生成。当前持续 live 开关保持关闭，页面不会把 fixture 或一次受控 gate 描述成持续采集。</p><ArxivAttribution /></LegalSection>
      <LegalSection index="04" title="官方链接"><p>期刊论文优先使用规范化 DOI 链接；无 DOI 的预印本使用 arXiv 官方落地页；必要时使用已验证的 OpenAlex record。系统不提供来源不明的 PDF 下载链接。</p></LegalSection>
      <LegalSection index="05" title="来源边界"><p>Adapter 在进入领域对象前执行字段 allowlist 和 denylist。摘要、正文、PDF/source URL、raw XML、comments、submitter、journal-ref 和认证材料不得进入队列、数据库、日志、API 或 UI。</p></LegalSection>
    </LegalPage>
  );
}
