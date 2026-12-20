export type BillingMode = "platform_credits" | "byok";

const MODE_KEY = "lumenx_billing_mode";
const CREDENTIAL_MAP_KEY = "lumenx_credential_map";
// Legacy single-credential keys retained for migration from older clients.
const CREDENTIAL_KEY = "lumenx_credential_ref";
const PROVIDER_KEY = "lumenx_credential_provider";

function readCredentialMap(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const raw = window.localStorage.getItem(CREDENTIAL_MAP_KEY);
  if (raw) {
    try {
      const parsed: unknown = JSON.parse(raw);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        const entries = Object.entries(parsed as Record<string, unknown>)
          .filter(([provider, ref]) => Boolean(provider) && provider !== "xiangongyun" && typeof ref === "string" && Boolean(ref));
        return Object.fromEntries(entries) as Record<string, string>;
      }
    } catch {
      // Ignore malformed local preferences and fall back to legacy migration.
    }
  }
  const legacyRef = window.localStorage.getItem(CREDENTIAL_KEY);
  const legacyProvider = window.localStorage.getItem(PROVIDER_KEY);
  if (legacyRef && legacyProvider && legacyProvider !== "xiangongyun") {
    const migrated = { [legacyProvider]: legacyRef };
    window.localStorage.setItem(CREDENTIAL_MAP_KEY, JSON.stringify(migrated));
    window.localStorage.removeItem(CREDENTIAL_KEY);
    window.localStorage.removeItem(PROVIDER_KEY);
    return migrated;
  }
  return {};
}

function writeCredentialMap(selections: Record<string, string>): void {
  const cleaned = Object.fromEntries(
    Object.entries(selections).filter(([provider, ref]) => Boolean(provider) && provider !== "xiangongyun" && typeof ref === "string" && Boolean(ref))
  );
  window.localStorage.removeItem(CREDENTIAL_KEY);
  window.localStorage.removeItem(PROVIDER_KEY);
  if (Object.keys(cleaned).length) window.localStorage.setItem(CREDENTIAL_MAP_KEY, JSON.stringify(cleaned));
  else window.localStorage.removeItem(CREDENTIAL_MAP_KEY);
}

export function getBillingMode(): BillingMode {
  if (typeof window === "undefined") return "platform_credits";
  return window.localStorage.getItem(MODE_KEY) === "byok" ? "byok" : "platform_credits";
}

export function getCredentialMap(): Record<string, string> {
  return { ...readCredentialMap() };
}

export function getCredentialRef(provider?: string | null): string | null {
  const map = readCredentialMap();
  if (provider) return map[provider] ?? null;
  const refs = Object.values(map);
  if (refs.length) return refs[0];
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(CREDENTIAL_KEY);
}

export function getCredentialProvider(): string | null {
  const providers = Object.keys(readCredentialMap());
  if (providers.length) return providers[0];
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(PROVIDER_KEY);
}

export function getCredentialRefs(): string[] {
  const refs = Object.values(readCredentialMap()).filter(Boolean);
  if (refs.length) return Array.from(new Set(refs));
  if (typeof window === "undefined") return [];
  const legacy = window.localStorage.getItem(CREDENTIAL_KEY);
  return legacy ? [legacy] : [];
}

export function saveComputePreferenceMap(mode: BillingMode, selections?: Record<string, string> | null): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(MODE_KEY, mode);
  if (mode === "byok") writeCredentialMap(selections || {});
  else {
    window.localStorage.removeItem(CREDENTIAL_MAP_KEY);
    window.localStorage.removeItem(CREDENTIAL_KEY);
    window.localStorage.removeItem(PROVIDER_KEY);
  }
}

export function saveComputePreference(mode: BillingMode, credentialRef?: string | null, provider?: string | null): void {
  if (typeof window === "undefined") return;
  saveComputePreferenceMap(mode, mode === "byok" && credentialRef && provider ? { [provider]: credentialRef } : {});
}
