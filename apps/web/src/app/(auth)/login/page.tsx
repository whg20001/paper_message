import Link from "next/link";

import { AuthForm } from "@/components/auth/auth-form";

export default function LoginPage() {
  return (
    <main className="auth-shell" id="main-content">
      <Link className="brand-link" href="/">PAPER DAILY</Link>
      <section className="auth-card" aria-labelledby="login-heading">
        <p className="eyebrow">WELCOME BACK</p>
        <h1 id="login-heading">登录论文日报</h1>
        <p className="lede">查看你订阅期刊的当前公开书目记录。</p>
        <AuthForm mode="login" />
        <p className="auth-switch">还没有账户？ <Link href="/register">立即注册</Link></p>
      </section>
    </main>
  );
}
