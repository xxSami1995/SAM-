"use client";
import { useRouter } from "next/navigation";

/** Client navigation with a hard-navigation fallback if the router does not move within 1.5s. */
export function go(router: any, href: string) {
  const target = new URL(href, location.href);
  router.push(href);
  setTimeout(() => {
    if (location.pathname + location.search !== target.pathname + target.search) location.href = target.href;
  }, 1500);
}

export default function A({ href, children, className, onClick, target, title }: any) {
  const router = useRouter();
  return (
    <a
      href={href}
      className={className}
      target={target}
      title={title}
      onClick={(e) => {
        onClick?.(e);
        if (target || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        go(router, href);
      }}
    >
      {children}
    </a>
  );
}
