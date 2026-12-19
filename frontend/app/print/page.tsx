"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { fmt, useApp } from "@/lib/app";

function Print() {
  const sp = useSearchParams();
  const r = sp.get("r") || "";
  const id = sp.get("id");
  const { schema, L } = useApp();
  const [d, setD] = useState<any>(null);
  useEffect(() => { api(`/print/${r}/${id}/`).then(setD); }, [r, id]);
  useEffect(() => { if (d) setTimeout(() => window.print(), 600); }, [d]);
  if (!d || !schema) return <div className="pad">...</div>;
  const x = d.record;
  const c = schema.company;
  const isInv = r === "salesinvoices";
  return (
    <div className="print-doc">
      <header>
        <div><h2>{c.name}</h2><div>{c.name_en}</div><div>{c.address}</div><div>الرقم الضريبي VAT: {c.vat_no}</div>{c.cr_no && <div>س.ت CR: {c.cr_no}</div>}</div>
        <img src="/logo.png" alt="" />
      </header>
      <h1>{isInv ? (d.customer?.vat_no ? "فاتورة ضريبية / Tax Invoice" : "فاتورة ضريبية مبسطة / Simplified Tax Invoice") : "سند قبض / Receipt voucher"}</h1>
      <div className="meta">
        <div><b>رقم / No:</b> {x.no}</div><div><b>التاريخ / Date:</b> {x.date}</div>
        <div><b>العميل / Customer:</b> {x.customer__str}</div>
        {d.customer?.vat_no && <div><b>الرقم الضريبي للعميل:</b> {d.customer.vat_no}</div>}
        {x.salesman__str && <div><b>المندوب / Salesman:</b> {x.salesman__str}</div>}
        {isInv && <div><b>طريقة الدفع / Payment:</b> {x.payment_type === "cash" ? "نقدي Cash" : "آجل Credit"}</div>}
      </div>
      {isInv ? (
        <>
          <table>
            <thead><tr><th>#</th><th>الصنف / Item</th><th>الكمية</th><th>السعر</th><th>خصم %</th><th>الضريبة %</th><th>الإجمالي</th></tr></thead>
            <tbody>
              {x.lines.map((l: any, i: number) => {
                const net = l.qty * l.unit_price * (1 - l.discount_pct / 100);
                return <tr key={i}><td>{i + 1}</td><td>{l.item__str}</td><td>{fmt(l.qty, "num")}</td><td>{fmt(l.unit_price, "money")}</td><td>{fmt(l.discount_pct, "num")}</td><td>{fmt(l.vat_rate, "num")}</td><td>{fmt(net * (1 + l.vat_rate / 100), "money")}</td></tr>;
              })}
            </tbody>
          </table>
          <div className="sum">
            <div><span>الإجمالي قبل الضريبة / Total excl. VAT</span><b>{fmt(x.subtotal - x.discount, "money")}</b></div>
            <div><span>ضريبة القيمة المضافة 15% / VAT</span><b>{fmt(x.vat, "money")}</b></div>
            <div className="g"><span>الإجمالي شامل الضريبة / Total incl. VAT</span><b>{fmt(x.total, "money")} SAR</b></div>
          </div>
          {d.qr_png && <div className="qr"><img src={d.qr_png} alt="ZATCA QR" /><small>{x.uuid}</small></div>}
        </>
      ) : (
        <div className="sum"><div className="g"><span>المبلغ / Amount</span><b>{fmt(x.amount, "money")} SAR</b></div><div><span>طريقة الدفع</span><b>{x.method}</b></div></div>
      )}
      <footer>SAM ERP — {c.name}</footer>
    </div>
  );
}

export default function Page() {
  return <Suspense><Print /></Suspense>;
}
