import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getSession } from "@/lib/data";
import { Onboarding } from "./Onboarding";

export const metadata: Metadata = { title: "Boas-vindas" };

export default async function BoasVindasPage() {
  const { profile } = await getSession();
  if (profile.onboarded) redirect("/");
  return <Onboarding />;
}
