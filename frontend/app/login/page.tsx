"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app";

const DEMO = [
  ["admin", "مدير النظام"], ["gm", "المدير العام"], ["factory", "مدير المصنع"], ["production", "مشرف الإنتاج"], ["qc", "مختبر الجودة"],
  ["purchasing", "المشتريات"], ["store", "أمين المستودع"], ["salesmanager", "مدير المبيعات"], ["sup_ruh", "مشرف فرع الرياض"],
  ["rep_ruh1", "مندوب الرياض"], ["accountant", "المحاسب"], ["hr", "الموارد البشرية"],
];

export default function Login() {
  const { t, lang, setLang, reload } = useApp();
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e?: any) => {
    e?.preventDefault();
    setBusy(true);
    setErr("");
    try {
      const r = await api("/auth/login/", { body: { username: u, password: p } });
      localStorage.setItem("sam_token", r.token);
      await reload();
      location.href = "/";
    } catch (x: any) {
      setErr(x.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <img src="/logo.png" alt="SAMA Oil" className="login-logo" />
        <h1>SAM</h1>
        <p className="muted">{lang === "ar" ? "نظام زيوت سما المتكامل لإدارة الموارد" : "SAMA Oil integrated ERP"}</p>
        <label>{t("username")}</label>
        <input className="inp" value={u} onChange={(e) => setU(e.target.value)} autoFocus autoCapitalize="none" />
        <label>{t("password")}</label>
        <input className="inp" type="password" value={p} onChange={(e) => setP(e.target.value)} />
        {err && <div className="err">{err}</div>}
        <button className="btn primary block" disabled={busy}>{t("login")}</button>
        <button type="button" className="link" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>{t("lang")}</button>
        <details className="demo">
          <summary>{t("demo")} (Sama@2026)</summary>
          <div className="demo-grid">
            {DEMO.map(([name, label]) => (
              <button type="button" key={name} className="chip" onClick={() => { setU(name); setP("Sama@2026"); }}>
                {label}<small>{name}</small>
              </button>
            ))}
          </div>
        </details>
      </form>
    </div>
  );
}
