"use client";
import Link from "@/components/A";
import { usePathname, useSearchParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, token } from "@/lib/api";
import { useApp } from "@/lib/app";
import Icon from "./Icon";

export default function Shell({ children, title }: { children: React.ReactNode; title?: string }) {
  const { schema, t, L, lang, setLang } = useApp();
  const [open, setOpen] = useState(false);
  const [openGroup, setOpenGroup] = useState<string | null>(null);
  const path = usePathname();
  const sp = useSearchParams();
  const router = useRouter();
  const current = sp.get("r");

  useEffect(() => {
    if (!token()) router.replace("/login/");
  }, [router]);
  useEffect(() => {
    if (schema && current) {
      const g = schema.menu.find((g: any) => g.items.some((i: any) => i.name === current));
      if (g) setOpenGroup(g.key);
    }
  }, [schema, current]);

  if (!schema) return <div className="center-load">{t("loading")}</div>;
  const isSalesman = schema.user.role === "salesman" || schema.user.van;

  const logout = async () => {
    try {
      await api("/auth/logout/", { method: "POST" });
    } catch {}
    localStorage.removeItem("sam_token");
    location.href = "/login/";
  };

  return (
    <div className="shell">
      <aside className={"side" + (open ? " open" : "")}>
        <div className="brand">
          <img src="/logo.png" alt="SAMA" />
          <div>
            <b>SAM</b>
            <small>{lang === "ar" ? schema.company?.name : schema.company?.name_en}</small>
          </div>
        </div>
        <nav onClick={(e) => (e.target as HTMLElement).closest("a") && setOpen(false)}>
          <Link className={"nav-top" + (path === "/" ? " active" : "")} href="/">
            <Icon name="dashboard" /> {t("dashboard")}
          </Link>
          {isSalesman && (
            <Link className={"nav-top" + (path.startsWith("/van") ? " active" : "")} href="/van/">
              <Icon name="van" /> {t("van")}
            </Link>
          )}
          {schema.menu.map((g: any) => (
            <div key={g.key} className="nav-group">
              <button className={"nav-top" + (openGroup === g.key ? " expanded" : "")} onClick={() => setOpenGroup(openGroup === g.key ? null : g.key)}>
                <Icon name={g.key} /> <span>{L(g.label)}</span>
                <i className="chev">▾</i>
              </button>
              {openGroup === g.key && (
                <div className="nav-items">
                  {g.items.map((i: any) => (
                    <Link key={i.name} href={`/list/?r=${i.name}`} className={current === i.name ? "active" : ""}>
                      {L(i.label)}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          ))}
          {schema.reports.length > 0 && (
            <Link className={"nav-top" + (path.startsWith("/reports") ? " active" : "")} href="/reports/">
              <Icon name="reports" /> {t("reports")}
            </Link>
          )}
          <Link className={"nav-top" + (path.startsWith("/tools") ? " active" : "")} href="/tools/">
            <Icon name="tools" /> {t("tools")}
          </Link>
        </nav>
      </aside>
      {open && <div className="scrim" onClick={() => setOpen(false)} />}
      <main className="main">
        <header className="top">
          <button className="icon-btn only-mobile" onClick={() => setOpen(true)} aria-label={t("menu")}>
            <Icon name="menu" />
          </button>
          <GlobalSearch />
          <div className="top-end">
            <button className="chip" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>
              {t("lang")}
            </button>
            <div className="user">
              <b>{schema.user.name}</b>
              <small>
                {schema.user.role_name}
                {schema.user.branch_name ? " · " + schema.user.branch_name : ""}
              </small>
            </div>
            <button className="icon-btn" onClick={logout} title={t("logout")}>
              <Icon name="logout" />
            </button>
          </div>
        </header>
        <div className="content">
          {title && <h1 className="page-title">{title}</h1>}
          {children}
        </div>
      </main>
    </div>
  );
}

function GlobalSearch() {
  const { t, L } = useApp();
  const [q, setQ] = useState("");
  const [res, setRes] = useState<any[]>([]);
  const [show, setShow] = useState(false);
  const timer = useRef<any>(null);
  useEffect(() => {
    clearTimeout(timer.current);
    if (q.trim().length < 2) {
      setRes([]);
      return;
    }
    timer.current = setTimeout(async () => setRes(await api(`/search/?q=${encodeURIComponent(q)}`)), 250);
  }, [q]);
  return (
    <div className="gsearch">
      <Icon name="search" size={18} />
      <input value={q} onChange={(e) => setQ(e.target.value)} onFocus={() => setShow(true)} onBlur={() => setTimeout(() => setShow(false), 200)} placeholder={t("searchAll")} />
      {show && res.length > 0 && (
        <div className="gsearch-pop">
          {res.map((g) => (
            <div key={g.resource}>
              <div className="gs-head">{L(g.label)}</div>
              {g.hits.map((h: any) => (
                <Link key={h.id} href={`/form/?r=${g.resource}&id=${h.id}`} onClick={() => setQ("")}>
                  {h.text}
                </Link>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
