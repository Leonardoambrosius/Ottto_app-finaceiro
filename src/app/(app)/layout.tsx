import { BottomNav } from "@/components/BottomNav";
import { getOnboardedSession } from "@/lib/data";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  await getOnboardedSession();
  return (
    <>
      {children}
      <BottomNav />
    </>
  );
}
