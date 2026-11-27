import { BottomNav } from "@/components/BottomNav";
import { getOnboardedContext } from "@/lib/store";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  await getOnboardedContext();
  return (
    <>
      {children}
      <BottomNav />
    </>
  );
}
