"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { IconChat, IconGear, IconList, IconPlus } from "./icons";

const ITEMS = [
  { href: "/", label: "Conversa", Icon: IconChat },
  { href: "/anotar", label: "Anotar", Icon: IconPlus },
  { href: "/extrato", label: "Extrato", Icon: IconList },
  { href: "/ajustes", label: "Ajustes", Icon: IconGear },
];

export function BottomNav() {
  const path = usePathname();
  return (
    <nav
      aria-label="Menu principal"
      className="fixed inset-x-0 bottom-0 z-10 border-t border-edge bg-paper/95 backdrop-blur"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      <ul className="mx-auto flex max-w-[600px] justify-around px-2">
        {ITEMS.map(({ href, label, Icon }) => {
          const active = href === "/" ? path === "/" : path.startsWith(href);
          return (
            <li key={href} className="flex-1">
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-[60px] flex-col items-center justify-center gap-1 text-[13px] font-bold ${active ? "text-ink" : "text-muted"}`}
              >
                <span className={`flex h-8 w-12 items-center justify-center rounded-full ${active ? "bg-sun-soft" : ""}`}>
                  <Icon size={20} />
                </span>
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
