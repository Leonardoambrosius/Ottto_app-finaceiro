"use client";

import { useTransition } from "react";
import { deleteEntry } from "@/app/actions";
import { IconTrash } from "@/components/icons";

export function DeleteButton({ id, label }: { id: string; label: string }) {
  const [pending, start] = useTransition();
  return (
    <button
      aria-label={`Apagar ${label}`}
      disabled={pending}
      onClick={() => {
        if (!confirm(`Apagar "${label}"?`)) return;
        start(async () => {
          const r = await deleteEntry(id);
          if (!r.ok) alert(r.error);
        });
      }}
      className="flex h-11 w-11 flex-none items-center justify-center rounded-xl text-muted disabled:opacity-40"
    >
      <IconTrash size={18} />
    </button>
  );
}
