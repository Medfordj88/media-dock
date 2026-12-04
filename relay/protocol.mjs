export const TOKEN = /^[a-f0-9]{64}$/;
export const HOST = TOKEN;
export const PAIR_TTL = 5 * 60 * 1000;
export const SESSION_TTL = 30 * 24 * 60 * 60 * 1000;
export const STALE = 90 * 1000;
export function randomToken() {
  return Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, "0")).join("");
}
export async function digest(value) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
}
export function sanitizeSnapshot(value) {
  if (!Array.isArray(value) || value.length > 64) throw new Error("Invalid services");
  return value.map(s => {
    if (!s || typeof s.name !== "string" || !s.name.trim() || s.name.length > 80 ||
        typeof s.reachable !== "boolean") throw new Error("Invalid service");
    const item={name:s.name, reachable:s.reachable};
    if(typeof s.native==="string" && /^[a-z0-9-]{1,32}$/.test(s.native)) item.native=s.native;
    return item;
  });
}
export function readCookie(header, name) {
  const matches = (header || "").split(";").map(x => x.trim()).filter(x => x.startsWith(name + "="));
  return matches.length === 1 ? matches[0].slice(name.length + 1) : "";
}
export function parseRoute(path) {
  const match = /^\/h\/([a-f0-9]{64})\/(agent|pair|exchange|revoke|status|dashboard|launch|devices|revoke-device)$/.exec(path);
  return match ? {id: match[1], action: match[2]} : null;
}

export function deviceLabel(value) {
  if (typeof value !== "string") return "Paired device";
  return value.replace(/[\x00-\x1f\x7f]/g,"").trim().slice(0,60) || "Paired device";
}
export function activeDevice(value,generation,now) {
  return !!value && value.generation===generation && value.expires>now;
}
