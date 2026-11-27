import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getContext } from "@/lib/store";
import { Onboarding } from "./Onboarding";

export const metadata: Metadata = { title: "Boas-vindas" };

export default async function BoasVindasPage() {
  const { profile } = await getContext();
  if (profile.onboarded) redirect("/");
  return <Onboarding />;
}
