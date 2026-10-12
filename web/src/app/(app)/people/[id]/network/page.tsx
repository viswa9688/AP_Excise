import { NetworkScreen } from "@/components/network-screen";

export const instant = false;

export default async function PersonNetworkPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <NetworkScreen id={id} />;
}
