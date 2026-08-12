"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";

import { LogoutButton } from "@/components/auth/logout-button";
import { apiClient } from "@/lib/api";

export function useAdminGuard() {
  const router = useRouter();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    void apiClient().GET("/api/v1/auth/me", { cache: "no-store" }).then((result) => {
      if (!result.data) {
        router.replace("/login");
        return;
      }
      if (result.data.role !== "admin") {
        router.replace("/not-found");
        return;
      }
      setReady(true);
    }).catch(() => router.replace("/login"));
  }, [router]);

  return ready;
}

export function AdminLayout({ children, section }: { children: ReactNode; section: string }) {
  return (
    <main className="admin-shell" id="main-content">
      <header className="admin-masthead">
        <Link className="brand-lockup" href="/feeds">
          <span className="brand-mark" aria-hidden="true">PD</span>
          <span><strong>Paper Daily</strong><small>管理与恢复</small></span>
        </Link>
        <nav className="admin-nav" aria-label="管理导航">
          <Link aria-current={section === "sources" ? "page" : undefined} href="/admin/sources">来源</Link>
          <Link aria-current={section === "failures" ? "page" : undefined} href="/admin/failures">失败</Link>
          <Link aria-current={section === "corrections" ? "page" : undefined} href="/admin/corrections">纠错</Link>
        </nav>
        <LogoutButton />
      </header>
      {children}
    </main>
  );
}

export function AdminLoading() {
  return <main className="admin-shell" id="main-content"><p className="status-message" role="status">正在验证管理员权限…</p></main>;
}
