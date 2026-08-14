import Link from "next/link";

import { AuthForm } from "@/components/auth/auth-form";

export default function RegisterPage() {
  return (
    <main className="auth-shell" id="main-content">
      <Link className="brand-link" href="/">PAPER DAILY</Link>
      <section className="auth-card" aria-labelledby="register-heading">
        <p className="eyebrow">CREATE ACCOUNT</p>
        <h1 id="register-heading">建立你的研究入口</h1>
        <p className="lede">只保存账户与公开书目元数据，不采集摘要、正文或 PDF。</p>
        <AuthForm mode="register" />
        <p className="auth-switch">已有账户？ <Link href="/login">前往登录</Link></p>
      </section>
    </main>
  );
}
