"use client";
import Link from "@/components/A";
import { Suspense, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { FkSelect } from "@/components/Field";
import { api } from "@/lib/api";
import { fmt, useApp } from "@/lib/app";

function Van() {
  const { schema, t, L, toast } = useApp();
  const [wh, setWh] = useState<any>(null);
  const [whLabel, setWhLabel] = useState("");
  const [stock, setStock] = useState<any>(null);
  const [cust, setCust] = useState<any>(null);
  const [custLabel, setCustLabel] = useState("");
  const [cart, setCart] = useState<Record<number, number>>({});
  const [ptype, setPtype] = useState("cash");
  const [collected, setCollected] = useState("");
  const [q, setQ] = useState("");
  const [last, setLast] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const load = () => api(`/van/stock/${wh ? "?warehouse=" + wh : ""}`).then(setStock);
  useEffect(() => { if (schema) load(); }, [schema, wh]); // eslint-disable-line
  if (!stock) return <div className="muted">{t("loading")}</div>;
  const items = stock.items.filter((i: any) => !q || (i.name + i.code).toLowerCase().includes(q.toLowerCase()));
  const lines = stock.items.filter((i: any) => cart[i.id]);
  const net = lines.reduce((a: number, i: any) => a + cart[i.id] * Number(i.price), 0);
  const vat = lines.reduce((a: number, i: any) => a + cart[i.id] * Number(i.price) * Number(i.vat_rate) / 100, 0);
  const add = (i: any, d: number) => setCart((c) => { const n = Math.max(0, Math.min(Number(i.qty), (c[i.id] || 0) + d)); const x = { ...c, [i.id]: n }; if (!n) delete x[i.id]; return x; });
  const sell = async () => {
    if (!cust) return toast(L(["اختر العميل", "Choose a customer"]), "err");
    setBusy(true);
    try {
      const r = await api("/van/sale/", { body: { customer: cust, warehouse: stock.warehouse?.id, payment_type: ptype, collected: ptype === "credit" ? collected : 0, lines: lines.map((i: any) => ({ item: i.id, qty: cart[i.id] })) } });
      setLast(r);
      setCart({});
      setCollected("");
      toast(`${t("done")}: ${r.no}`);
      load();
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  return (
    <>
      <div className="page-head">
        <h1 className="page-title">{t("van")} {stock.warehouse && <small className="muted">— {stock.warehouse.name}</small>}</h1>
        {schema.user.role !== "salesman" && (
          <div style={{ minWidth: 260 }}><FkSelect refRes="warehouses" params="&kind=van" value={wh} label={whLabel} onChange={(id, text) => { setWh(id); setWhLabel(text); setCart({}); }} /></div>
        )}
      </div>
      {last && <div className="card ok-box">✓ {last.no} — {fmt(last.total, "money")} SAR <Link className="btn" href={`/print/?r=salesinvoices&id=${last.id}`} target="_blank">{t("print")}</Link></div>}
      <div className="van-grid">
        <div>
          <div className="card filters"><input className="inp" placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
          {!stock.items.length && <div className="card muted">{t("vanEmpty")}</div>}
          <div className="prod-grid">
            {items.map((i: any) => (
              <div key={i.id} className={"prod" + (cart[i.id] ? " in" : "")}>
                <b>{i.name}</b>
                <small className="muted">{i.code} · {t("available")}: {fmt(i.qty, "num")}</small>
                <div className="prod-foot">
                  <span className="price">{fmt(i.price, "money")}</span>
                  <div className="qty">
                    <button onClick={() => add(i, -1)}>−</button><span>{cart[i.id] || 0}</span><button onClick={() => add(i, 1)}>+</button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="card cart">
          <h3>{t("cart")}</h3>
          <label>{t("customer")}</label>
          <FkSelect refRes="customers" value={cust} label={custLabel} onChange={(id, text) => { setCust(id); setCustLabel(text); }} />
          <div className="seg">
            <button className={ptype === "cash" ? "on" : ""} onClick={() => setPtype("cash")}>{t("cash")}</button>
            <button className={ptype === "credit" ? "on" : ""} onClick={() => setPtype("credit")}>{t("credit")}</button>
          </div>
          {lines.map((i: any) => <div key={i.id} className="cart-line"><span>{i.name}</span><b>{cart[i.id]} × {fmt(i.price, "money")}</b></div>)}
          <div className="cart-line"><span>{t("net")}</span><b>{fmt(net, "money")}</b></div>
          <div className="cart-line"><span>{t("vat")}</span><b>{fmt(vat, "money")}</b></div>
          <div className="cart-line grand"><span>{t("total")}</span><b>{fmt(net + vat, "money")}</b></div>
          {ptype === "credit" && (<><label>{t("collected")}</label><input className="inp num" type="number" value={collected} onChange={(e) => setCollected(e.target.value)} /></>)}
          <button className="btn primary block" disabled={busy || !lines.length} onClick={sell}>{t("checkout")}</button>
        </div>
      </div>
    </>
  );
}

export default function Page() {
  return <Suspense><Shell><Van /></Shell></Suspense>;
}
