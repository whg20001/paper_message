import { SubscriptionSettings } from "@/components/subscriptions/subscription-settings";

export default async function SubscriptionDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SubscriptionSettings subscriptionId={id} />;
}
