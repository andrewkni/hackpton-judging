import { notFound } from "next/navigation";

export const dynamicParams = false;

export function generateStaticParams() {
  return ["venues", "judges", "practice", "live", "finalists"].map((step) => ({ step }));
}

export default async function Page({ params }: { params: Promise<{ step: string }> }) {
  const { step } = await params;
  if (!generateStaticParams().some((route) => route.step === step)) notFound();
  return null;
}
