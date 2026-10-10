import { DocumentDetailView } from "@/components/document-detail";

export const instant = false;

export default async function DocumentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <DocumentDetailView id={id} />;
}
