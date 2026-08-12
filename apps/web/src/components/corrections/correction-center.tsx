"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type User = components["schemas"]["UserPublic"];
type Correction = components["schemas"]["CorrectionResponse"];
type FieldName = components["schemas"]["CorrectionCreate"]["field_name"];

const fields: { value: FieldName; label: string }[] = [
  { value: "title", label: "标题" },
  { value: "author_name", label: "作者姓名" },
  { value: "author_affiliation", label: "作者机构" },
  { value: "container_title", label: "期刊 / 来源名称" },
  { value: "publication_date", label: "发表日期" },
  { value: "volume_issue_pages", label: "卷期页码" },
  { value: "identifier", label: "DOI / arXiv 标识" },
  { value: "other_bibliographic", label: "其他公开书目信息" },
];

export function CorrectionCenter({ initialPaperId }: { initialPaperId?: number }) {
  const [user, setUser] = useState<User | null>(null);
  const [items, setItems] = useState<Correction[]>([]);
  const [paperId, setPaperId] = useState(initialPaperId?.toString() ?? "");
  const [fieldName, setFieldName] = useState<FieldName>("title");
  const [claimedValue, setClaimedValue] = useState("");
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    const api = apiClient();
    const [me, corrections] = await Promise.all([
      api.GET("/api/v1/auth/me", { cache: "no-store" }),
      api.GET("/api/v1/corrections", { cache: "no-store" }),
    ]);
    if (!me.data) {
      window.location.assign("/login");
      return;
    }
    if (!corrections.data) throw new Error(publicApiError(corrections.error, "无法加载纠错记录。"));
    setUser(me.data);
    setItems(corrections.data.items);
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load().catch(() => setMessage("无法加载纠错记录。"));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmitting(true);
    setMessage(null);
    try {
      const parsedPaperId = Number(paperId);
      if (!Number.isSafeInteger(parsedPaperId) || parsedPaperId <= 0) throw new Error("请输入有效的内部论文编号。");
      const csrf = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/corrections", {
        body: { paper_id: parsedPaperId, field_name: fieldName, claimed_value: claimedValue, reason },
        headers: { "x-csrf-token": csrf },
      });
      if (!result.data) throw new Error(publicApiError(result.error, "纠错请求未提交。"));
      setClaimedValue("");
      setReason("");
      setMessage("纠错请求已记录；它不会自动修改书目元数据。");
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "纠错请求未提交。");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="dashboard-shell correction-shell" id="main-content">
      <DashboardNav email={user?.email} role={user?.role} />
      <section className="correction-hero"><p className="section-kicker">Corrections / Public metadata</p><h1>书目信息纠错</h1><p>提交作者、机构、标题或标识问题。管理员只处理请求状态，不会自动覆盖来源事实。</p></section>
      <div className="correction-layout">
        <form className="correction-form" onSubmit={submit}>
          <label><span>内部论文编号</span><input inputMode="numeric" min="1" onChange={(event) => setPaperId(event.target.value)} required value={paperId} /></label>
          <label><span>纠错字段</span><select onChange={(event) => setFieldName(event.target.value as FieldName)} value={fieldName}>{fields.map((field) => <option key={field.value} value={field.value}>{field.label}</option>)}</select></label>
          <label><span>建议值</span><textarea maxLength={500} onChange={(event) => setClaimedValue(event.target.value)} required rows={4} value={claimedValue} /></label>
          <label><span>理由（至少 10 个字符）</span><textarea maxLength={1000} minLength={10} onChange={(event) => setReason(event.target.value)} required rows={6} value={reason} /></label>
          <p className="field-hint">请勿提交私人邮箱、账号凭据、全文或 PDF。文本只会作为纯文本展示。</p>
          <button className="primary-button" disabled={submitting} type="submit">{submitting ? "正在提交…" : "提交纠错请求"}</button>
          {message ? <p className="form-message" role="status">{message}</p> : null}
        </form>
        <section className="correction-history" aria-labelledby="correction-history-heading"><div className="rule-heading"><p className="section-kicker">History / {items.length.toString().padStart(2, "0")}</p><h2 id="correction-history-heading">我的请求</h2></div>{items.map((item) => <article key={item.id}><div><span className={`ops-state ${item.status}`}>{statusLabel(item.status)}</span><small>{new Date(item.created_at).toLocaleString("zh-CN")}</small></div><h3><Link href={`/papers/${item.paper_id}`}>{item.paper_title}</Link></h3><p><strong>{item.field_name}</strong> → {item.claimed_value}</p><blockquote>{item.reason}</blockquote>{item.resolution_note ? <p className="resolution-note">处理说明：{item.resolution_note}</p> : null}</article>)}{items.length === 0 ? <p className="admin-empty">还没有纠错请求。</p> : null}</section>
      </div>
    </main>
  );
}

function statusLabel(status: Correction["status"]) {
  return { pending: "待处理", accepted: "已接受", rejected: "已拒绝" }[status];
}
