"use client";
import Link, { go } from "@/components/A";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import Shell from "@/components/Shell";
import { Cell } from "@/components/Cell";
import { FkSelect } from "@/components/Field";
import Icon from "@/components/Icon";
import { api, download, qs } from "@/lib/api";
import { fmt, useApp } from "@/lib/app";

function List() {
  const sp = useSearchParams();
  const router = useRouter();
  const r = sp.get("r") || "";
  const { schema, t, L, toast, lang, ask } = useApp();
  const res = schema?.resources?.[r];
  const [data, setData] = useState<any>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState<Record<string, any>>({});
  const [flabels, setFlabels] = useState<Record<string, string>>({});
  const [importRes, setImportRes] = useState<any>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const timer = useRef<any>(null);

  useEffect(() => {
    const init: Record<string, any> = {};
    sp.forEach((v, k) => { if (k !== "r") init[k] = v; });
    setFilters(init);
    setSearch("");
    setPage(1);
    setImportRes(null);
  }, [r]); // eslint-disable-line

  const load = async () => {
    if (!res) return;
    try {
      setData(await api(`/r/${r}/` + qs({ search, page, ...filters })));
    } catch (e: any) {
      toast(e.message, "err");
    }
  };
  useEffect(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(load, 250);
  }, [r, search, page, filters, res]); // eslint-disable-line

  if (!res) return <div className="muted">{schema ? t("noData") : t("loading")}</div>;
  const fmap: Record<string, any> = Object.fromEntries(res.fields.map((f: any) => [f.name, f]));
  const canAdd = res.perms.includes("add") && !res.readonly_all;
  const filterList: string[] = [...res.filters, ...(res.has_status && !res.filters.includes("status") ? ["status"] : [])];

  const doImport = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const x = await api(`/r/${r}/import/`, { body: fd });
      setImportRes(x);
      toast(`${t("done")}: +${x.created} / ~${x.updated}`, x.errors.length ? "err" : "ok");
      load();
    } catch (e: any) {
      toast(e.message, "err");
    }
  };
  const runCollection = async (a: any) => {
    if (!await ask(L(a.label) + "؟")) return;
    try {
      const x = await api(`/r/${r}/run/${a.name}/`, { method: "POST" });
      toast(`${t("done")} ${x.total !== undefined ? fmt(x.total, "money") : ""}`);
      load();
    } catch (e: any) {
      toast(e.message, "err");
    }
  };

  const statusChoices = res.has_status ? Object.entries(schema.statuses).map(([k, v]: any) => [k, L(v)]) : [];

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">{L(res.label)}</h1>
        <div className="toolbar">
          {canAdd && (
            <Link className="btn primary" href={`/form/?r=${r}`}><Icon name="plus" size={18} /> {t("new")}</Link>
          )}
          {res.collection_actions.filter((a: any) => res.perms.includes(a.perm)).map((a: any) => (
            <button key={a.name} className="btn" onClick={() => runCollection(a)}>{L(a.label)}</button>
          ))}
          <button className="btn" onClick={() => download(`/r/${r}/export/` + qs({ search, fmt: "xlsx", lang, ...filters }))}>{t("export")}</button>
          <button className="btn ghost" onClick={() => download(`/r/${r}/export/` + qs({ search, fmt: "csv", lang, ...filters }))}>{t("exportCsv")}</button>
          {canAdd && (
            <>
              <button className="btn ghost" onClick={() => download(`/r/${r}/template/`)}>{t("template")}</button>
              <button className="btn ghost" onClick={() => fileRef.current?.click()}>{t("import")}</button>
              <input ref={fileRef} type="file" accept=".xlsx,.csv" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) doImport(f); e.target.value = ""; }} />
            </>
          )}
        </div>
      </div>
      <div className="filters card">
        <div className="search-box">
          <Icon name="search" size={18} />
          <input className="inp" placeholder={t("search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        </div>
        {filterList.map((f) => {
          const meta = fmap[f];
          if (f === "status")
            return (
              <select key={f} className="inp" value={filters.status || ""} onChange={(e) => { setFilters({ ...filters, status: e.target.value }); setPage(1); }}>
                <option value="">{L(["الحالة: الكل", "Status: all"])}</option>
                {statusChoices.map(([k, l]: any) => <option key={k} value={k}>{l}</option>)}
              </select>
            );
          if (!meta) return null;
          if (meta.type === "fk")
            return (
              <div key={f} className="filter-fk">
                <FkSelect refRes={meta.ref} value={filters[f]} label={flabels[f] ? L(meta.label) + ": " + flabels[f] : ""} onChange={(id, text) => { setFilters({ ...filters, [f]: id || "" }); setFlabels({ ...flabels, [f]: text }); setPage(1); }} />
                {!filters[f] && <span className="ph">{L(meta.label)}</span>}
              </div>
            );
          if (meta.type === "choice")
            return (
              <select key={f} className="inp" value={filters[f] || ""} onChange={(e) => { setFilters({ ...filters, [f]: e.target.value }); setPage(1); }}>
                <option value="">{L(meta.label)}: {t("all")}</option>
                {meta.choices.map(([v, l]: any) => <option key={v} value={v}>{l}</option>)}
              </select>
            );
          return null;
        })}
        {"date" in fmap && (
          <>
            <input className="inp" type="date" value={filters.date_from || ""} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} title="from" />
            <input className="inp" type="date" value={filters.date_to || ""} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} title="to" />
          </>
        )}
      </div>
      {importRes && (
        <div className="card">
          <b>{t("importResult")}:</b> +{importRes.created} / ~{importRes.updated}
          {importRes.errors.map((e: any, i: number) => <div key={i} className="err">Row {e.row}: {e.error}</div>)}
        </div>
      )}
      <div className="card table-card">
        <div className="table-scroll">
          <table className="tbl">
            <thead>
              <tr>{res.list.map((c: string) => <th key={c}>{fmap[c] ? L(fmap[c].label) : c}</th>)}{res.extra.includes("balance") && <th>{t("balance")}</th>}</tr>
            </thead>
            <tbody>
              {data?.results?.map((row: any) => (
                <tr key={row.id} onClick={() => go(router, `/form/?r=${r}&id=${row.id}`)}>
                  {res.list.map((c: string) => (
                    <td key={c} className={["decimal", "int"].includes(fmap[c]?.type) ? "num" : ""}><Cell meta={fmap[c]} row={row} name={c} /></td>
                  ))}
                  {res.extra.includes("balance") && <td className="num">{fmt(row.balance, "money")}</td>}
                </tr>
              ))}
              {data && !data.results.length && (
                <tr><td colSpan={res.list.length + 1} className="muted center">{t("noData")}</td></tr>
              )}
            </tbody>
          </table>
        </div>
        {data && (
          <div className="pager">
            <span className="muted">{data.count} {t("records")}</span>
            <button className="btn ghost" disabled={!data.previous} onClick={() => setPage(page - 1)}>‹</button>
            <span>{t("page")} {page} {t("of")} {Math.max(1, Math.ceil(data.count / 25))}</span>
            <button className="btn ghost" disabled={!data.next} onClick={() => setPage(page + 1)}>›</button>
          </div>
        )}
      </div>
    </>
  );
}

export default function Page() {
  return (
    <Suspense>
      <Shell>
        <List />
      </Shell>
    </Suspense>
  );
}
