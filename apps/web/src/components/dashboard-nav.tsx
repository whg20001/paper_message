"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { LogoutButton } from "@/components/auth/logout-button";

const links = [
  { href: "/feeds", label: "今日日报" },
  { href: "/subscriptions", label: "研究关注" },
  { href: "/corrections", label: "纠错" },
];

export function DashboardNav({ email, role }: { email?: string | null | undefined; role?: "user" | "admin" | null | undefined }) {
  const pathname = usePathname();
  return (
    <header className="dashboard-nav">
      <Link className="brand-lockup" href="/feeds" aria-label="Paper Daily 今日日报">
        <span className="brand-mark" aria-hidden="true">PD</span>
        <span><strong>Paper Daily</strong><small>只读书目日报</small></span>
      </Link>
      <nav className="dashboard-links" aria-label="主要导航">
        {[...links, ...(role === "admin" ? [{ href: "/admin/sources", label: "管理" }] : [])].map((link) => (
          <Link
            aria-current={pathname.startsWith(link.href) ? "page" : undefined}
            className={pathname.startsWith(link.href) ? "active" : undefined}
            href={link.href}
            key={link.href}
          >
            {link.label}
          </Link>
        ))}
      </nav>
      <div className="nav-account">
        {email ? <span title={email}>{email}</span> : null}
        <LogoutButton />
      </div>
    </header>
  );
}
