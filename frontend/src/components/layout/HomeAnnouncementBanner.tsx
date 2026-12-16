import { connection } from "next/server";
import { sharedRead } from "@/lib/shared-read";
import { HomeAnnouncementBannerClient } from "./HomeAnnouncementBannerClient";

interface AnnouncementPayload {
  enabled: boolean;
  messages: string[];
  rotation_seconds: number;
}

const apiUrl =
  process.env.API_PROXY_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8001";

// One reader per language. `locale` is one of the five the router accepts, so the
// map cannot grow with the traffic.
const readers = new Map<string, () => Promise<AnnouncementPayload | null>>();

/**
 * The banner's content, shared by every page for a second.
 *
 * It was asked for on every render, with no time limit, because "the endpoint is
 * cheap". Once the API was slow, each visitor's page waited for it in memory, and
 * a crawler was enough to crash the server. An administrator who edits the banner
 * still sees it at the next load.
 */
function fetchAnnouncement(locale: string): Promise<AnnouncementPayload | null> {
  let reader = readers.get(locale);
  if (!reader) {
    reader = sharedRead<AnnouncementPayload | null>({
      read: async () => {
        const res = await fetch(
          `${apiUrl}/api/v2/home/announcement?locale=${encodeURIComponent(locale)}`,
          { cache: "no-store", signal: AbortSignal.timeout(3000) },
        );
        if (!res.ok) throw new Error(`announcement answered ${res.status}`);
        return (await res.json()) as AnnouncementPayload;
      },
      fallback: null,
      ttlMs: 1_000,
    });
    readers.set(locale, reader);
  }
  return reader();
}

interface HomeAnnouncementBannerProps {
  locale: string;
}

export async function HomeAnnouncementBanner({ locale }: HomeAnnouncementBannerProps) {
  // Rendered per request, as the uncached fetch made it: see signup-status.ts.
  await connection();
  const data = await fetchAnnouncement(locale);
  if (!data || !data.enabled || data.messages.length === 0) {
    return null;
  }
  return (
    <HomeAnnouncementBannerClient
      messages={data.messages}
      rotationSeconds={data.rotation_seconds}
    />
  );
}
