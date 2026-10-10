import { Shell } from "@/components/shell";

export const instant = false;

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <Shell>{children}</Shell>;
}
