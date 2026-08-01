"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

export function FeedHistory({ currentDate, subscriptionId }: { currentDate?: string | undefined; subscriptionId?: string | undefined }) {
  const router = useRouter();
  const [date, setDate] = useState(currentDate ?? new Date().toISOString().slice(0, 10));
  const open = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const query = subscriptionId ? `?subscription_id=${encodeURIComponent(subscriptionId)}` : "";
    router.push(`/feeds/${date}${query}`);
  };
  return <form className="history-picker" onSubmit={open}><label htmlFor="feed-date">历史日期</label><input id="feed-date" max={new Date().toISOString().slice(0, 10)} onChange={(event) => setDate(event.target.value)} required type="date" value={date} /><button className="secondary-button" type="submit">打开快照</button></form>;
}
