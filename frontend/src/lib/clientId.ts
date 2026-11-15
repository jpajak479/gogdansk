const STORAGE_KEY = 'trasa-gdansk:client-id'

/** Identyfikator tej przeglądarki (UUID), wysyłany w nagłówku X-Client-Id; zastępuje logowanie. */
export function getClientId(): string {
  try {
    const existing = localStorage.getItem(STORAGE_KEY)
    if (existing) return existing
    const created = crypto.randomUUID()
    localStorage.setItem(STORAGE_KEY, created)
    return created
  } catch {
    return crypto.randomUUID() // pamięć lokalna zablokowana: identyfikator tylko na czas sesji
  }
}
