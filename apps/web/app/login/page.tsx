"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const router = useRouter();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    const res = await fetch("/v1/auth/login", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      setErr("Login failed");
      return;
    }
    router.push("/");
  }

  return (
    <div className="login">
      <h1>Dashboard session</h1>
      <p style={{ color: "var(--muted)", fontSize: 13 }}>Ourbit keys never enter this form. Read-only market mode works after session if auth is enabled.</p>
      <form onSubmit={onSubmit}>
        <input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Username" autoComplete="username" />
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" autoComplete="current-password" />
        <button className="primary" type="submit">
          Sign in
        </button>
        {err ? <div className="err">{err}</div> : null}
      </form>
    </div>
  );
}
