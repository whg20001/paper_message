import { notFound } from "next/navigation";

import { DailyFeed } from "@/components/feeds/daily-feed";

export default async function FeedHistoryPage({
  params,
  searchParams,
}: {
  params: Promise<{ date: string }>;
  searchParams: Promise<{ subscription_id?: string }>;
}) {
  const [{ date }, { subscription_id: subscriptionId }] = await Promise.all([params, searchParams]);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) notFound();
  return <DailyFeed feedDate={date} subscriptionId={subscriptionId} />;
}
