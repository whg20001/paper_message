"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type Mode = "login" | "register";
type LoginRequest = components["schemas"]["LoginRequest"];
type RegisterRequest = components["schemas"]["RegisterRequest"];

export function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<"idle" | "submitting">("idle");
  const [message, setMessage] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setStatus("submitting");
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const api = apiClient();
      if (mode === "register") {
        const body: RegisterRequest = { email, password };
        const result = await api.POST("/api/v1/auth/register", {
          body,
          headers: { "x-csrf-token": csrfToken },
        });
        if (!result.data) {
          throw new Error(publicApiError(result.error, "注册请求未完成，请检查输入。"));
        }
        setMessage("账户已处理，请登录继续。");
        setPassword("");
        return;
      }
      const body: LoginRequest = { email, password };
      const result = await api.POST("/api/v1/auth/login", {
        body,
        headers: { "x-csrf-token": csrfToken },
      });
      if (!result.data) {
        throw new Error(publicApiError(result.error, "邮箱或密码不正确。"));
      }
      router.push("/subscriptions");
      router.refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "请求失败，请重试。");
    } finally {
      setStatus("idle");
    }
  };

  const isRegister = mode === "register";
  return (
    <form className="auth-form" onSubmit={submit}>
      <div className="field-group">
        <label htmlFor={`${mode}-email`}>邮箱</label>
        <input
          id={`${mode}-email`}
          name="email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
          maxLength={320}
        />
      </div>
      <div className="field-group">
        <label htmlFor={`${mode}-password`}>密码</label>
        <input
          id={`${mode}-password`}
          name="password"
          type="password"
          autoComplete={isRegister ? "new-password" : "current-password"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
          minLength={isRegister ? 15 : 1}
          maxLength={256}
        />
        {isRegister ? <p className="field-hint">至少 15 个字符，不要求特殊字符组合。</p> : null}
      </div>
      {message ? <p className="form-message" role="status">{message}</p> : null}
      <button className="primary-button" type="submit" disabled={status === "submitting"}>
        {status === "submitting" ? "正在提交…" : isRegister ? "创建账户" : "登录"}
      </button>
    </form>
  );
}
