"use client";
import { fmt, useApp } from "@/lib/app";
import { Status } from "./Field";

export function Cell({ meta, row, name }: { meta: any; row: any; name: string }) {
  const { lang } = useApp();
  const v = row[name];
  if (name === "status") return <Status code={v} />;
  if (name === "result" || name === "lot_status") return <Status code={v} />;
  if (!meta) return <>{fmt(v, undefined, lang)}</>;
  if (meta.type === "fk") return <>{row[name + "__str"] ?? ""}</>;
  if (meta.type === "choice") {
    const c = meta.choices.find((x: any) => x[0] === v);
    return <>{c ? c[1] : v}</>;
  }
  return <>{fmt(v, meta.type, lang)}</>;
}
