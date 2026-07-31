import { SubscriptionFeed } from "@/components/papers/subscription-feed";

export default async function SubscriptionFeedPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SubscriptionFeed subscriptionId={id} />;
}
