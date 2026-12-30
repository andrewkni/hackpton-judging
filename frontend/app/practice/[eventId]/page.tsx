import { notFound } from "next/navigation";
import JudgePractice from "./JudgePractice";

export default async function Page({ params }: { params: Promise<{ eventId: string }> }) {
  const { eventId } = await params;
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(eventId)) notFound();
  return <JudgePractice eventId={eventId} />;
}
