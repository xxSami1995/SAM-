"use client";
import { fmt } from "@/lib/app";

export function Columns({ data, height = 180 }: { data: { label: string; value: any }[]; height?: number }) {
  const max = Math.max(1, ...data.map((d) => Number(d.value) || 0));
  return (
    <div className="cols" style={{ height }}>
      {data.map((d, i) => (
        <div key={i} className="col" title={`${d.label}: ${fmt(d.value, "money")}`}>
          <div className="bar" style={{ height: `${((Number(d.value) || 0) / max) * 100}%` }} />
          <span>{d.label}</span>
        </div>
      ))}
    </div>
  );
}

export function HBars({ data }: { data: { label: string; value: any }[] }) {
  const max = Math.max(1, ...data.map((d) => Number(d.value) || 0));
  if (!data.length) return <div className="muted pad">—</div>;
  return (
    <div className="hbars">
      {data.map((d, i) => (
        <div key={i} className="hbar">
          <span className="lbl">{d.label}</span>
          <div className="track"><div style={{ width: `${((Number(d.value) || 0) / max) * 100}%` }} /></div>
          <b>{fmt(d.value, "money")}</b>
        </div>
      ))}
    </div>
  );
}

export function Tank({ name, value, capacity }: { name: string; value: number; capacity: number }) {
  const pct = capacity ? Math.min(100, (Number(value) / Number(capacity)) * 100) : 0;
  return (
    <div className="tank" title={`${fmt(value, "num")} / ${fmt(capacity, "num")} L`}>
      <div className="tank-body"><div className="tank-fill" style={{ height: pct + "%" }} /><b>{pct.toFixed(0)}%</b></div>
      <small>{name}</small>
    </div>
  );
}
