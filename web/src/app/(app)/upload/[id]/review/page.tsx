import { ReviewScreen } from "@/components/review-screen";

export const instant = false;

export default async function ReviewPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ReviewScreen id={id} />;
}
