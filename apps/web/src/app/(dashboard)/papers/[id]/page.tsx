import { notFound } from "next/navigation";

import { PaperDetail } from "@/components/papers/paper-detail";

export default async function PaperPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const paperId = Number(id);
  if (!Number.isSafeInteger(paperId) || paperId <= 0) {
    notFound();
  }
  return <PaperDetail paperId={paperId} />;
}
