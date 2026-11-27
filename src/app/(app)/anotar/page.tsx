import type { Metadata } from "next";
import { Registrar } from "./Registrar";

export const metadata: Metadata = { title: "Anotar" };

export default function AnotarPage() {
  return <Registrar />;
}
