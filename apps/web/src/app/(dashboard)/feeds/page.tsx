import { DailyFeed } from "@/components/feeds/daily-feed";

export default async function FeedsPage({ searchParams }: { searchParams: Promise<{ subscription_id?: string }> }) {
  const { subscription_id: subscriptionId } = await searchParams;
  return <DailyFeed subscriptionId={subscriptionId} />;
}
