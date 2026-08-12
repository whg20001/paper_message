import { CorrectionCenter } from "@/components/corrections/correction-center";

export default async function CorrectionsPage({ searchParams }: { searchParams: Promise<{ paper_id?: string }> }) {
  const params = await searchParams;
  const parsed = params.paper_id ? Number(params.paper_id) : Number.NaN;
  return Number.isSafeInteger(parsed) && parsed > 0
    ? <CorrectionCenter initialPaperId={parsed} />
    : <CorrectionCenter />;
}
