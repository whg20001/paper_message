"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiClient, fetchCsrfToken } from "@/lib/api";

export function LogoutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  const logout = async () => {
    setBusy(true);
    try {
      const csrfToken = await fetchCsrfToken();
      await apiClient().POST("/api/v1/auth/logout", {
        headers: { "x-csrf-token": csrfToken },
      });
    } finally {
      router.push("/login");
      router.refresh();
      setBusy(false);
    }
  };

  return (
    <button className="text-button" type="button" onClick={logout} disabled={busy}>
      {busy ? "正在退出…" : "退出"}
    </button>
  );
}
