"use client";
import Link from "@/components/A";
import { Suspense, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { Columns, HBars, Tank } from "@/components/Charts";
import { api } from "@/lib/api";
import { fmt, useApp } from "@/lib/app";

function Dash() {
  const { t, L, schema, lang } = useApp();
  const [d, setD] = useState<any>(null);
  useEffect(() => {
    if (schema) api("/dashboard/").then(setD).catch(() => {});
  }, [schema]);
  if (!d) return <div className="muted">{t("loading")}</div>;
  const k = d.kpis;
  const cards: [string, any][] = [["salesToday", k.sales_today], ["salesMonth", k.sales_month], ["profitMonth", k.profit_month], ["stockValue", k.stock_value], ["ar", k.ar], ["ap", k.ap]];
  if (k.custody !== null && k.custody !== undefined) cards.unshift(["custody", k.custody]);
  const pend = [
    ["qcinspections", d.pending.qc, ["فحوصات جودة معلقة", "Pending QC"]], ["purchaseorders", d.pending.po, ["أوامر شراء مسودة", "Draft POs"]],
    ["purchaserequisitions", d.pending.pr, ["طلبات شراء للاعتماد", "PRs to approve"]], ["stocktransfers", d.pending.transfers, ["تحويلات بالطريق", "Transfers in transit"]],
    ["leaverequests", d.pending.leaves, ["طلبات إجازة", "Leave requests"]],
  ].filter((x) => schema.resources[x[0] as string]);
  return (
    <>
      <div className="kpis">
        {cards.map(([key, v]) => (
          <div key={key} className="kpi"><small>{t(key)}</small><b>{fmt(v, "money")}</b><i>SAR</i></div>
        ))}
      </div>
      <div className="grid2">
        <div className="card"><h3>{t("sales14")}</h3><Columns data={d.sales_days} /></div>
        <div className="card"><h3>{t("byBranch")}</h3><HBars data={d.by_branch} /></div>
        <div className="card"><h3>{t("topItems")}</h3><HBars data={d.top_items} /></div>
        <div className="card">
          <h3>{t("pending")}</h3>
          <div className="pend">
            {pend.map(([r, n, lab]: any) => (
              <Link key={r} href={`/list/?r=${r}`} className="pend-item"><span>{L(lab)}</span><b className={n ? "hot" : ""}>{n}</b></Link>
            ))}
          </div>
          <h3 style={{ marginTop: 16 }}>{t("production")}</h3>
          <div className="pend">
            {Object.entries(d.production).map(([st, n]: any) => (
              <Link key={st} href={`/list/?r=productionorders&status=${st}`} className="pend-item"><span>{L(schema.statuses[st])}</span><b>{n}</b></Link>
            ))}
          </div>
        </div>
        {d.tanks.length > 0 && (
          <div className="card"><h3>{t("tanks")}</h3><div className="tanks">{d.tanks.map((x: any) => <Tank key={x.label} name={x.label} value={x.value} capacity={x.capacity} />)}</div></div>
        )}
        <div className="card">
          <h3>{t("recent")}</h3>
          <table className="tbl compact"><tbody>
            {d.recent.map((r: any) => (
              <tr key={r.id}><td><Link href={`/form/?r=salesinvoices&id=${r.id}`}>{r.no}</Link></td><td>{r.customer}</td><td className="num">{fmt(r.total, "money")}</td></tr>
            ))}
          </tbody></table>
        </div>
      </div>
    </>
  );
}

export default function Page() {
  const { t, schema } = useApp();
  return (
    <Suspense>
      <Shell title={schema ? `${t("welcome")}، ${schema.user.name}` : ""}>
        <Dash />
      </Shell>
    </Suspense>
  );
}
