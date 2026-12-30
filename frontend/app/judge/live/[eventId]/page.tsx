import JudgeLive from "./JudgeLive";

export default async function LiveJudgePage({ params }: { params: Promise<{ eventId: string }> }) {
  return <JudgeLive eventId={(await params).eventId} />;
}
