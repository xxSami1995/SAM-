"use client";
import { go } from "@/components/A";
import { useSearchParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { FkSelect } from "@/components/Field";
import { api, download, qs } from "@/lib/api";
import { fmt, useApp } from "@/lib/app";

function Reports() {
  const sp = useSearchParams();
  const router = useRouter();
  const key = sp.get("k") || "";
  const { schema, t, L, toast, lang } = useApp();
  const [meta, setMeta] = useState<any>(null);
  const [params, setParams] = useState<any>({});
  const [labels, setLabels] = useState<any>({});
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api("/reports/").then(setMeta); }, []);
  useEffect(() => { setData(null); setParams({}); }, [key]);
  if (!schema || !meta) return <div className="muted">{t("loading")}</div>;
  const list = schema.reports;
  if (!key)
    return (
      <>
        <h1 className="page-title">{t("reports")}</h1>
        <div className="report-grid">
          {list.map((r: any) => (
            <button key={r.key} className="card report-tile" onClick={() => go(router, `/reports/?k=${r.key}`)}>
              <b>{L(r.label)}</b><small className="muted">{L(schema.modules[r.module] || ["", ""])}</small>
            </button>
          ))}
        </div>
      </>
    );
  const rep = meta[key];
  const run = async () => {
    setBusy(true);
    try { setData(await api(`/reports/${key}/` + qs(params))); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  return (
    <>
      <div className="page-head">
        <div><a className="muted" onClick={() => go(router, "/reports/")}>‹ {t("reports")}</a><h1 className="page-title">{L(rep.label)}</h1></div>
        <div className="toolbar">
          <button className="btn" onClick={() => download(`/reports/${key}/` + qs({ ...params, fmt: "xlsx", lang }))}>{t("export")}</button>
          <button className="btn ghost" onClick={() => window.print()}>{t("print")}</button>
        </div>
      </div>
      <div className="card filters">
        {rep.params.map((p: any) => (
          <div key={p.key} className="fld">
            <label>{L(p.label)}</label>
            {p.type === "fk" ? (
              <FkSelect refRes={p.ref} value={params[p.key]} label={labels[p.key]} onChange={(id, text) => { setParams({ ...params, [p.key]: id }); setLabels({ ...labels, [p.key]: text }); }} />
            ) : p.type === "choice" ? (
              <select className="inp" value={params[p.key] || ""} onChange={(e) => setParams({ ...params, [p.key]: e.target.value })}>
                <option value="">{t("all")}</option>
                {p.choices.map(([v, l]: any) => <option key={v} value={v}>{l}</option>)}
              </select>
            ) : p.type === "bool" ? (
              <input type="checkbox" checked={!!params[p.key]} onChange={(e) => setParams({ ...params, [p.key]: e.target.checked ? 1 : "" })} />
            ) : (
              <input className="inp" type={p.type === "date" ? "date" : "text"} value={params[p.key] || ""} onChange={(e) => setParams({ ...params, [p.key]: e.target.value })} />
            )}
          </div>
        ))}
        <button className="btn primary" disabled={busy} onClick={run}>{t("run")}</button>
      </div>
      {data && (
        <div className="card table-card">
          <div className="table-scroll">
            <table className="tbl">
              <thead><tr>{data.columns.map((c: any) => <th key={c.key}>{L(c.label)}</th>)}</tr></thead>
              <tbody>
                {data.rows.map((row: any, i: number) => (
                  <tr key={i}>{data.columns.map((c: any) => <td key={c.key} className={c.type !== "text" ? "num" : ""}>{fmt(row[c.key], c.type, lang)}</td>)}</tr>
                ))}
                {!data.rows.length && <tr><td colSpan={data.columns.length} className="center muted">{t("noData")}</td></tr>}
              </tbody>
              {data.totals && (
                <tfoot><tr>{data.columns.map((c: any, i: number) => <td key={c.key} className="num">{i === 0 ? t("total") : fmt(data.totals[c.key], c.type, lang)}</td>)}</tr></tfoot>
              )}
            </table>
          </div>
        </div>
      )}
    </>
  );
}

export default function Page() {
  return <Suspense><Shell><Reports /></Shell></Suspense>;
}
