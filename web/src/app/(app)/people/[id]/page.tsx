import { PersonScreen } from "@/components/person-screen";

export const instant = false;

export default async function PersonPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PersonScreen id={id} />;
}
