"use client";
import Link from "@/components/A";
import { Suspense, useRef, useState } from "react";
import Shell from "@/components/Shell";
import { api, download } from "@/lib/api";
import { useApp } from "@/lib/app";

function Tools() {
  const { schema, t, L, toast, ask } = useApp();
  const ref = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  if (!schema) return null;
  const admin = schema.user.superuser || schema.user.role === "admin";
  const importable = Object.values(schema.resources).filter((r: any) => r.perms.includes("add") && !r.readonly_all && !r.lines);
  const restore = async (f: File) => {
    if (!await ask(t("restoreWarn"))) return;
    const fd = new FormData();
    fd.append("file", f);
    setBusy(true);
    try { await api("/restore/", { body: fd }); toast(t("done")); setTimeout(() => (location.href = "/login/"), 1200); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  return (
    <>
      <h1 className="page-title">{t("tools")}</h1>
      {admin && (
        <div className="card">
          <h3>{t("backup")} / {t("restore")}</h3>
          <p className="muted">{L(["نسخة كاملة من بيانات النظام بصيغة JSON. يوصى أيضاً بالنسخ الاحتياطي اليومي لقاعدة البيانات عبر سكربت الخادم.", "Full JSON copy of all data. A daily database backup also runs on the server via the scheduled script."])}</p>
          <div className="toolbar">
            <button className="btn primary" onClick={() => download("/backup/")}>{t("backup")}</button>
            <button className="btn danger" disabled={busy} onClick={() => ref.current?.click()}>{t("restore")}</button>
            <input ref={ref} type="file" accept=".json" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) restore(f); e.target.value = ""; }} />
          </div>
        </div>
      )}
      <div className="card">
        <h3>{t("import")} (Excel / CSV)</h3>
        <p className="muted">{L(["حمّل القالب، املأ البيانات في ورقة data (يمكن استخدام الرمز code للربط)، ثم استورد الملف من صفحة القائمة. السجلات ذات الرمز الموجود يتم تحديثها.", "Download the template, fill the data sheet (use codes for references), then import it from the list page. Existing codes are updated."])}</p>
        <div className="report-grid">
          {importable.map((r: any) => (
            <div key={r.name} className="card report-tile">
              <b>{L(r.label)}</b>
              <div className="toolbar">
                <button className="btn ghost" onClick={() => download(`/r/${r.name}/template/`)}>{t("template")}</button>
                <Link className="btn ghost" href={`/list/?r=${r.name}`}>{t("open")}</Link>
              </div>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}

export default function Page() {
  return <Suspense><Shell><Tools /></Shell></Suspense>;
}
