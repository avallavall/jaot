export const CONSENT_KEY = "jaot_cookie_consent";

/**
 * That the visitor has seen the cookie notice. JAOT sets essential cookies
 * only, so there is no choice to record: the notice informs and is dismissed.
 */
export interface ConsentState {
  essential: true;
  timestamp: string;
}

export function getConsent(): ConsentState | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(CONSENT_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    // An answer stored while the banner still asked about analytics carries an
    // extra `analytics` field. It still counts: that visitor has seen the notice.
    if (
      typeof parsed === "object" &&
      parsed !== null &&
      (parsed as Record<string, unknown>).essential === true &&
      typeof (parsed as Record<string, unknown>).timestamp === "string"
    ) {
      return { essential: true, timestamp: (parsed as { timestamp: string }).timestamp };
    }
    return null;
  } catch {
    return null;
  }
}

export function setConsent(): void {
  const state: ConsentState = { essential: true, timestamp: new Date().toISOString() };
  try {
    localStorage.setItem(CONSENT_KEY, JSON.stringify(state));
  } catch {
    // Storage refused (private window, blocked site data): the notice shows
    // again on the next visit.
  }
}
