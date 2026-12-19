"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app";

export function FkSelect({ refRes, value, label, onChange, disabled, params = "" }: { refRes: string; value: any; label?: string; onChange: (id: any, text: string) => void; disabled?: boolean; params?: string }) {
  const { t } = useApp();
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState<any[]>([]);
  const [open, setOpen] = useState(false);
  const timer = useRef<any>(null);
  useEffect(() => {
    if (!open || !refRes) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        setOpts(await api(`/lookup/${refRes}/?search=${encodeURIComponent(q)}${params}`));
      } catch {
        setOpts([]);
      }
    }, 200);
  }, [q, open, refRes, params]);
  if (disabled) return <input className="inp" value={label || ""} disabled />;
  return (
    <div className="fk">
      <input
        className="inp"
        value={open ? q : label || ""}
        placeholder={t("search")}
        onFocus={() => {
          setOpen(true);
          setQ("");
        }}
        onBlur={() => setTimeout(() => setOpen(false), 200)}
        onChange={(e) => setQ(e.target.value)}
      />
      {value && !open && (
        <button type="button" className="fk-clear" onClick={() => onChange(null, "")}>
          ×
        </button>
      )}
      {open && (
        <div className="fk-pop">
          {opts.length === 0 && <div className="muted pad">{t("noData")}</div>}
          {opts.map((o) => (
            <div key={o.id} className={"fk-opt" + (o.id === value ? " sel" : "")} onMouseDown={() => onChange(o.id, o.text)}>
              {o.text}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function Field({ meta, value, label, onChange, disabled }: { meta: any; value: any; label?: string; onChange: (v: any, text?: string) => void; disabled?: boolean }) {
  const { L } = useApp();
  const ro = disabled || meta.readonly;
  switch (meta.type) {
    case "fk":
      return <FkSelect refRes={meta.ref} value={value} label={label} onChange={onChange} disabled={ro} />;
    case "choice":
      return (
        <select className="inp" value={value ?? ""} disabled={ro} onChange={(e) => onChange(e.target.value)}>
          <option value="">—</option>
          {meta.choices.map(([v, l]: any) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      );
    case "bool":
      return (
        <label className="switch">
          <input type="checkbox" checked={!!value} disabled={ro} onChange={(e) => onChange(e.target.checked)} />
          <span />
        </label>
      );
    case "textarea":
      return <textarea className="inp" rows={2} value={value ?? ""} disabled={ro} onChange={(e) => onChange(e.target.value)} />;
    case "json":
      return (
        <textarea
          className="inp mono"
          rows={4}
          defaultValue={value ? JSON.stringify(value, null, 1) : ""}
          disabled={ro}
          onBlur={(e) => {
            try {
              onChange(e.target.value ? JSON.parse(e.target.value) : {});
            } catch {}
          }}
        />
      );
    case "decimal":
    case "int":
      return <input className="inp num" type="number" step="any" value={value ?? ""} disabled={ro} onChange={(e) => onChange(e.target.value === "" ? null : e.target.value)} />;
    case "date":
      return <input className="inp" type="date" value={value ?? ""} disabled={ro} onChange={(e) => onChange(e.target.value || null)} />;
    case "time":
      return <input className="inp" type="time" value={value ?? ""} disabled={ro} onChange={(e) => onChange(e.target.value || null)} />;
    case "datetime":
      return <input className="inp" value={value ? String(value).replace("T", " ").slice(0, 16) : ""} disabled />;
    case "password":
      return <input className="inp" type="password" autoComplete="new-password" value={value ?? ""} disabled={ro} onChange={(e) => onChange(e.target.value)} />;
    default:
      return <input className="inp" value={value ?? ""} disabled={ro} onChange={(e) => onChange(e.target.value)} />;
  }
}

export function Status({ code }: { code: string }) {
  const { schema, L } = useApp();
  if (!code) return null;
  const lab = schema?.statuses?.[code];
  return <span className={"badge st-" + code}>{lab ? L(lab) : code}</span>;
}
