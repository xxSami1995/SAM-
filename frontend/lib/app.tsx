"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, token } from "./api";
import { UI } from "./i18n";

type Ctx = {
  schema: any;
  lang: "ar" | "en";
  setLang: (l: "ar" | "en") => void;
  t: (k: string) => string;
  L: (pair: any) => string;
  reload: () => Promise<void>;
  toast: (msg: string, kind?: "ok" | "err") => void;
  ask: (msg: string) => Promise<boolean>;
};

const AppCtx = createContext<Ctx>(null as any);
export const useApp = () => useContext(AppCtx);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [schema, setSchema] = useState<any>(null);
  const [lang, setLangState] = useState<"ar" | "en">("ar");
  const [dialog, setDialog] = useState<{ msg: string; done: (v: boolean) => void } | null>(null);
  const ask = (msg: string) => new Promise<boolean>((resolve) => setDialog({ msg, done: (v) => { setDialog(null); resolve(v); } }));
  const [toasts, setToasts] = useState<{ id: number; msg: string; kind: string }[]>([]);

  useEffect(() => {
    const l = (localStorage.getItem("sam_lang") as "ar" | "en") || "ar";
    setLangState(l);
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  const setLang = (l: "ar" | "en") => {
    localStorage.setItem("sam_lang", l);
    setLangState(l);
  };
  const reload = useCallback(async () => {
    if (!token()) return;
    setSchema(await api("/schema/"));
  }, []);
  useEffect(() => {
    reload().catch(() => {});
  }, [reload]);

  const t = (k: string) => (UI[k] ? UI[k][lang === "ar" ? 0 : 1] : k);
  const L = (pair: any) => (Array.isArray(pair) ? pair[lang === "ar" ? 0 : 1] || pair[0] : pair ?? "");
  const toast = (msg: string, kind: "ok" | "err" = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((x) => [...x, { id, msg, kind }]);
    setTimeout(() => setToasts((x) => x.filter((y) => y.id !== id)), kind === "err" ? 7000 : 3500);
  };

  return (
    <AppCtx.Provider value={{ schema, lang, setLang, t, L, reload, toast, ask }}>
      {children}
      {dialog && (
        <div className="modal-back" onClick={() => dialog.done(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <p>{dialog.msg}</p>
            <div className="toolbar">
              <button className="btn primary" autoFocus onClick={() => dialog.done(true)}>{lang === "ar" ? "تأكيد" : "Confirm"}</button>
              <button className="btn ghost" onClick={() => dialog.done(false)}>{lang === "ar" ? "إلغاء" : "Cancel"}</button>
            </div>
          </div>
        </div>
      )}
      <div className="toasts">
        {toasts.map((x) => (
          <div key={x.id} className={"toast " + x.kind} onClick={() => setToasts((s) => s.filter((y) => y.id !== x.id))}>
            {x.msg}
          </div>
        ))}
      </div>
    </AppCtx.Provider>
  );
}

export function fmt(v: any, type?: string, lang: string = "ar") {
  if (v === null || v === undefined || v === "") return "";
  if (type === "money" || type === "decimal" || type === "num") {
    const n = Number(v);
    if (isNaN(n)) return String(v);
    return n.toLocaleString(lang === "ar" ? "en-US" : "en-US", { maximumFractionDigits: type === "money" ? 2 : 3, minimumFractionDigits: type === "money" ? 2 : 0 });
  }
  if (type === "bool") return v ? "✓" : "—";
  if (type === "datetime") return String(v).replace("T", " ").slice(0, 16);
  return String(v);
}
