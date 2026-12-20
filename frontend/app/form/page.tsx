"use client";
import Link, { go } from "@/components/A";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { Cell } from "@/components/Cell";
import { Field, Status } from "@/components/Field";
import Icon from "@/components/Icon";
import { api } from "@/lib/api";
import { fmt, useApp } from "@/lib/app";

const SALES_LINES = ["salesinvoices", "salesreturns"];
const PURCHASE_LINES = ["purchaseorders", "goodsreceipts"];
const FLOW = ["draft", "released", "blend_qc", "blend_approved", "final_qc", "done"];

function Form() {
  const sp = useSearchParams();
  const router = useRouter();
  const r = sp.get("r") || "";
  const id = sp.get("id");
  const { schema, t, L, toast, lang, ask } = useApp();
  const res = schema?.resources?.[r];
  const [rec, setRec] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!res) return;
    if (id) api(`/r/${r}/${id}/`).then(setRec).catch((e) => toast(e.message, "err"));
    else {
      const u = schema.user;
      const init: any = { lines: [] };
      const names = res.fields.map((f: any) => f.name);
      if (names.includes("branch") && u.branch) { init.branch = u.branch; init.branch__str = u.branch_name; }
      if (names.includes("salesman") && u.role === "salesman") { init.salesman = u.id; init.salesman__str = u.name; }
      if (names.includes("warehouse") && u.van && r !== "stockcounts") { init.warehouse = u.van; init.warehouse__str = L(["سيارتي", "My van"]); }
      if (names.includes("date")) init.date = new Date().toISOString().slice(0, 10);
      res.fields.forEach((f: any) => { if (f.type === "bool" && f.name === "active") init.active = true; });
      setRec(init);
    }
  }, [r, id, res]); // eslint-disable-line

  if (!res || !rec) return <div className="muted">{t("loading")}</div>;
  const isNew = !id;
  const locked = !isNew && res.has_status && rec.status && !["draft", "active"].includes(rec.status) && !["qcinspections"].includes(r);
  const canEdit = !res.readonly_all && (isNew ? res.perms.includes("add") : res.perms.includes("change")) && !locked;
  const set = (k: string, v: any, text?: string) => setRec((x: any) => ({ ...x, [k]: v, ...(text !== undefined ? { [k + "__str"]: text } : {}) }));

  const payload = () => {
    const out: any = {};
    res.fields.forEach((f: any) => {
      if (!f.readonly && rec[f.name] !== undefined) out[f.name] = rec[f.name] === "" && !["text", "textarea", "password", "choice"].includes(f.type) ? null : rec[f.name] ?? (["text", "textarea"].includes(f.type) ? "" : null);
    });
    if (res.lines) out.lines = (rec.lines || []).filter((l: any) => l.item || l.account || l.employee).map((l: any) => {
      const o: any = {};
      res.lines.forEach((f: any) => { if (!f.readonly && l[f.name] !== undefined && l[f.name] !== "") o[f.name] = l[f.name]; });
      return o;
    });
    return out;
  };
  const save = async () => {
    setBusy(true);
    try {
      const saved = isNew ? await api(`/r/${r}/`, { body: payload() }) : await api(`/r/${r}/${id}/`, { method: "PUT", body: payload() });
      toast(t("saved"));
      if (isNew) go(router, `/form/?r=${r}&id=${saved.id}`);
      else setRec(saved);
      return saved;
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  };
  const del = async () => {
    if (!await ask(t("confirmDelete"))) return;
    try {
      await api(`/r/${r}/${id}/`, { method: "DELETE" });
      toast(t("deleted"));
      go(router, `/list/?r=${r}`);
    } catch (e: any) {
      toast(e.message, "err");
    }
  };
  const act = async (a: any) => {
    if (!await ask(`${t("confirmAction")}: ${L(a.label)}`)) return;
    setBusy(true);
    try {
      if (canEdit && rec.status === "draft") await api(`/r/${r}/${id}/`, { method: "PUT", body: payload() });
      const x = await api(`/r/${r}/${id}/do/${a.name}/`, { body: { qty_produced: rec.qty_produced, qty_rejected: rec.qty_rejected } });
      setRec(x.record);
      toast(t("done"));
      if (x.created?.resource) {
        toast(`${t("created")} ${x.created.no}`);
        go(router, `/form/?r=${x.created.resource}&id=${x.created.id}`);
      }
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  };

  const actions = !isNew ? res.actions.filter((a: any) => a.when.includes(rec.status) && res.perms.includes(a.perm) && !(r === "qcinspections" && rec.result !== "pending" && rec.result !== "hold")) : [];
  const title = isNew ? `${L(res.label)} - ${t("new")}` : `${L(res.label)} ${rec.no || rec.code || rec.lot_no || rec.username || ""}`;
  const HIDE = ["qr", "invoice_hash", "uuid", "status", "created_by", "created_at", "approved_by", "approved_at"];
  const mainFields = [...res.fields.filter((f: any) => !HIDE.includes(f.name) && f.name !== "note"), ...res.fields.filter((f: any) => f.name === "note")];

  return (
    <>
      <div className="page-head">
        <div>
          <Link href={`/list/?r=${r}`} className="muted">‹ {L(res.label)}</Link>
          <h1 className="page-title">{title} {rec.status && <Status code={rec.status} />} {r === "qcinspections" && rec.result && <Status code={rec.result} />}</h1>
        </div>
        <div className="toolbar">
          {actions.map((a: any) => (
            <button key={a.name} className={"btn " + (["reject", "cancel", "hold"].includes(a.name) ? "danger" : "accent")} disabled={busy} onClick={() => act(a)}>{L(a.label)}</button>
          ))}
          {canEdit && <button className="btn primary" disabled={busy} onClick={save}>{t("save")}</button>}
          {!isNew && res.printable && rec.status === "posted" && <Link className="btn" href={`/print/?r=${r}&id=${id}`} target="_blank">{t("print")}</Link>}
          {!isNew && res.perms.includes("delete") && !res.readonly_all && !locked && <button className="btn ghost danger" onClick={del}><Icon name="trash" size={18} /></button>}
        </div>
      </div>
      {r === "productionorders" && !isNew && (
        <div className="flow card">
          {FLOW.map((s, i) => (
            <div key={s} className={"step" + (FLOW.indexOf(rec.status) >= i ? " on" : "") + (rec.status === s ? " cur" : "")}><i>{i + 1}</i><span>{L(schema.statuses[s])}</span></div>
          ))}
        </div>
      )}
      <div className="card">
        <div className="form-grid">
          {mainFields.map((f: any) => (
            <div key={f.name} className={"fld" + (f.type === "textarea" || f.type === "json" ? " wide" : "")}>
              <label>{L(f.label)}{f.required && !f.readonly && canEdit ? " *" : ""}</label>
              <Field meta={f} value={rec[f.name]} label={rec[f.name + "__str"]} disabled={!canEdit && !(r === "productionorders" && rec.status === "blend_approved" && ["qty_produced", "qty_rejected"].includes(f.name))} onChange={(v, text) => set(f.name, v, text)} />
              {f.help && <small className="muted">{f.help}</small>}
            </div>
          ))}
          {res.extra.includes("balance") && !isNew && (
            <div className="fld"><label>{t("balance")}</label><input className="inp num" disabled value={fmt(rec.balance, "money")} /></div>
          )}
        </div>
      </div>
      {res.lines && <Lines r={r} res={res} rec={rec} setRec={setRec} canEdit={canEdit} />}
      {res.related && Object.entries(res.related).map(([rel, cols]: any) => (
        <div key={rel} className="card table-card">
          <h3>{t("related")}</h3>
          <div className="table-scroll">
            <table className="tbl compact">
              <thead><tr>{cols.map((c: any) => <th key={c.name}>{L(c.label)}</th>)}</tr></thead>
              <tbody>{(rec[rel] || []).map((row: any, i: number) => <tr key={i}>{cols.map((c: any) => <td key={c.name}><Cell meta={c} row={row} name={c.name} /></td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>
      ))}
      {!isNew && (rec.created_by__str || rec.approved_by__str) && (
        <p className="muted small">{rec.created_by__str} · {fmt(rec.created_at, "datetime")} {rec.approved_by__str ? ` — ✓ ${rec.approved_by__str} ${fmt(rec.approved_at, "datetime")}` : ""}</p>
      )}
    </>
  );
}

function Lines({ r, res, rec, setRec, canEdit }: any) {
  const { t, L, lang } = useApp();
  const lines = rec.lines || [];
  const setLine = (i: number, patch: any) => setRec((x: any) => ({ ...x, lines: x.lines.map((l: any, j: number) => (j === i ? { ...l, ...patch } : l)) }));
  const onItem = async (i: number, id: any, text: string) => {
    setLine(i, { item: id, item__str: text });
    if (!id) return;
    if (SALES_LINES.includes(r) || PURCHASE_LINES.includes(r)) {
      const info = await api(`/item-info/?item=${id}&customer=${rec.customer || ""}&warehouse=${rec.warehouse || ""}`);
      setLine(i, SALES_LINES.includes(r) ? { unit_price: info.price, vat_rate: info.vat_rate, ...(r === "salesinvoices" ? { discount_pct: info.discount_pct } : {}), _avail: info.available } : { unit_price: Number(info.avg_cost).toFixed(4), vat_rate: info.vat_rate });
    }
  };
  const hasMoney = res.lines.some((f: any) => f.name === "unit_price");
  const lineTotal = (l: any) => {
    const g = Number(l.qty || 0) * Number(l.unit_price || 0);
    const net = g * (1 - Number(l.discount_pct || 0) / 100);
    return net * (1 + Number(l.vat_rate || 0) / 100);
  };
  const sum = lines.reduce((a: number, l: any) => a + lineTotal(l), 0);
  return (
    <div className="card table-card">
      <h3>{t("lines")}</h3>
      <div className="table-scroll">
        <table className="tbl lines">
          <thead><tr><th>#</th>{res.lines.map((f: any) => <th key={f.name}>{L(f.label)}</th>)}{hasMoney && <th>{t("total")}</th>}{canEdit && <th />}</tr></thead>
          <tbody>
            {lines.map((l: any, i: number) => (
              <tr key={i}>
                <td>{i + 1}</td>
                {res.lines.map((f: any) => (
                  <td key={f.name} className={f.type === "fk" ? "w-fk" : ""}>
                    {canEdit && !f.readonly ? (
                      <Field meta={f} value={l[f.name]} label={l[f.name + "__str"]} onChange={(v, text) => (f.name === "item" ? onItem(i, v, text || "") : setLine(i, { [f.name]: v, ...(text !== undefined ? { [f.name + "__str"]: text } : {}) }))} />
                    ) : (
                      <Cell meta={f} row={l} name={f.name} />
                    )}
                    {f.name === "qty" && l._avail !== undefined && l._avail !== null && <small className="muted">{t("available")}: {fmt(l._avail, "num")}</small>}
                  </td>
                ))}
                {hasMoney && <td className="num">{fmt(lineTotal(l), "money", lang)}</td>}
                {canEdit && <td><button className="icon-btn danger" onClick={() => setRec((x: any) => ({ ...x, lines: x.lines.filter((_: any, j: number) => j !== i) }))}><Icon name="trash" size={16} /></button></td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="lines-foot">
        {canEdit && <button className="btn ghost" onClick={() => setRec((x: any) => ({ ...x, lines: [...(x.lines || []), { qty: 1, vat_rate: 15 }] }))}><Icon name="plus" size={16} /> {t("addLine")}</button>}
        {hasMoney && (
          <div className="totals">
            {rec.subtotal !== undefined && rec.id ? (
              <>
                <span>{L(["قبل الخصم", "Subtotal"])}: <b>{fmt(rec.subtotal, "money")}</b></span>
                <span>{L(["الخصم", "Discount"])}: <b>{fmt(rec.discount, "money")}</b></span>
                <span>{t("vat")}: <b>{fmt(rec.vat, "money")}</b></span>
                <span className="grand">{t("total")}: <b>{fmt(rec.total, "money")}</b></span>
              </>
            ) : (
              <span className="grand">{t("total")}: <b>{fmt(sum, "money")}</b></span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <Suspense>
      <Shell>
        <Form />
      </Shell>
    </Suspense>
  );
}
