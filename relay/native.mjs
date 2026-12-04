import {TOKEN, randomToken, digest, readCookie} from "./protocol.mjs";
import catalog from "./apps.json" with {type:"json"};
import { STALE } from "./protocol.mjs";
export const APP_NAMES = Object.keys(catalog);
export {catalog};
export function canLaunch(snapshot, apps, app) {
  return typeof app==="string" && Object.hasOwn(apps,app) && !!snapshot?.services?.some(s=>s.reachable && s.native===app);
}
export const APP_COOKIE = "__Host-md-app";
export const MAX_BODY = 5 * 1024 * 1024;
export const APP_PATH = "/_md/";
const MUTATING = new Set(["POST","PUT","PATCH","DELETE"]);
const METHODS = new Set(["GET","HEAD",...MUTATING]);
const REQ = new Set(["accept","accept-language","content-type","authorization","x-api-key","x-requested-with","x-csrf-token","x-xsrf-token","requestverificationtoken","cookie","range","if-none-match","if-modified-since"]);
const RES = new Set(["content-type","content-disposition","content-range","accept-ranges","etag","last-modified","www-authenticate","location","set-cookie","content-security-policy"]);
const responseHeaders = {"Cache-Control":"no-store","Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY"};
export const error = (status, message) => new Response(message,{status,headers:{...responseHeaders,"Content-Type":"text/plain; charset=utf-8"}});
export function appOrigins(env, id) {
  if (!TOKEN.test(id) || env.NATIVE_HOST_ID !== id || !/^[a-z0-9-]+$/.test(env.NATIVE_SUBDOMAIN || "")) return {};
  return Object.fromEntries(APP_NAMES.map(app=>[app,"https://media-dock-"+app+"."+env.NATIVE_SUBDOMAIN+".workers.dev"]));
}
export function safePath(path) {
  if (typeof path !== "string" || path.length > 8192 || !path.startsWith("/") || path.startsWith("//") || /[\r\n\\#]/.test(path)) return false;
  const raw=path.split("?")[0];
  let decoded;
  try { decoded=decodeURIComponent(raw); } catch { return false; }
  return !decoded.startsWith("//") && !decoded.startsWith(APP_PATH) && !/[\\\r\n\x00]/.test(decoded) &&
    !decoded.split("/").some(x=>x===".."||x===".") && !/%(?:2f|5c|2e|25)/i.test(raw);
}
export function safeBrowserRequest(request) {
  const u=new URL(request.url), method=request.method;
  if (!METHODS.has(method) || request.headers.has("Upgrade")) return false;
  const site=request.headers.get("Sec-Fetch-Site");
  if (site && !["same-origin","none"].includes(site)) return false;
  const origin=request.headers.get("Origin");
  return (!origin || origin===u.origin) && (!MUTATING.has(method) || origin===u.origin);
}
export function stripRelayCookies(value) {
  return (value||"").split(";").map(x=>x.trim()).filter(x=>x && !/^__Host-md-/i.test(x)).join("; ");
}
export function cleanCookie(value) {
  const parts=value.split(";").map(x=>x.trim());
  if (!/^[^=;\s]+=[^\r\n]*$/.test(parts[0]) || /^__Host-md-/i.test(parts[0])) return null;
  return [parts[0],...parts.slice(1).filter(x=>! /^(domain|secure|samesite|partitioned)(=|$)/i.test(x)), "Secure","SameSite=Strict"].join("; ");
}
export function safeLocation(value, origin, port, path="/") {
  try {
    const url=new URL(value,origin+path);
    if (url.pathname.startsWith("//") || /[\\\r\n]/.test(url.pathname)) return null;
    if (url.origin===origin) return url.pathname+url.search+url.hash;
    if (["http:","https:"].includes(url.protocol) && ["127.0.0.1","localhost"].includes(url.hostname) && url.port===String(port)) return url.pathname+url.search+url.hash;
  } catch {}
  return null;
}
export async function makeGrant(host, app, origin, deviceKey, session) {
  const token=randomToken();
  const hash=await digest(token);
  const key="grant:"+app+":"+hash, index="grant-index:"+app+":"+deviceKey;
  await host.ctx.storage.transaction(async tx=>{
    const old=await tx.get(index);
    if(old) await tx.delete(old);
    await tx.put(key,{deviceKey,generation:session.generation,expires:Date.now()+60000});
    await tx.put(index,key);
  });
  // No secret in query strings or Referer headers.
  return Response.json({url:origin+"/_md/connect#"+token},{headers:responseHeaders});
}
async function validDevice(tx, info) {
  if (!info || info.expires <= Date.now()) return false;
  const generation=await tx.get("generation")||"initial";
  const device=await tx.get(info.deviceKey);
  return device && device.generation===generation && info.generation===generation && device.expires>Date.now();
}
export async function nativeFetch(host, request) {
  const u=new URL(request.url), app=request.headers.get("X-MD-App"), id=request.headers.get("X-MD-Host");
  const origins=appOrigins(host.env,id);
  if (!Object.hasOwn(origins,app)) return error(403,"Native access disabled");
  const store=host.ctx.storage;
  async function availability() {
    const snapshot=await store.get("snapshot");
    if(!snapshot || Date.now()-snapshot.time>=STALE ||
       !host.ctx.getWebSockets().some(s=>s.readyState===1))return error(503,"Home server offline");
    if(!canLaunch(snapshot,origins,app))return error(403,"Native application not enabled on host");
    return null;
  }
  if (u.pathname==="/exchange" && request.method==="POST") {
    const token=await request.text();
    if (!TOKEN.test(token)) return error(401,"Invalid grant");
    const key="grant:"+app+":"+await digest(token);
    const session=randomToken(), sessionKey="app:"+app+":"+await digest(session);
    const ok=await store.transaction(async tx=>{
      const grant=await tx.get(key);
      if (!await validDevice(tx,grant)) {await tx.delete(key);return false;}
      await tx.delete(key);
      // Keep one active app session per paired device, so relaunches cannot grow storage unbounded.
      const previous=await tx.get("app-index:"+app+":"+grant.deviceKey);
      if(previous) await tx.delete(previous);
      const device=await tx.get(grant.deviceKey);
      await tx.put(sessionKey,{deviceKey:grant.deviceKey,generation:grant.generation,expires:device.expires});
      await tx.put("app-index:"+app+":"+grant.deviceKey,sessionKey);
      return true;
    });
    if(!ok) return error(401,"Grant expired");
    const unavailable=await availability();
    if(unavailable)return unavailable;
    return new Response("OK",{headers:{...responseHeaders,"Set-Cookie":APP_COOKIE+"="+session+"; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=2592000"}});
  }
  if (u.pathname!=="/request" || request.method!=="POST") return error(404,"Not found");
  const session=request.headers.get("X-MD-Session")||"";
  if(!TOKEN.test(session)) return error(401,"Open this app from Media Dock");
  const key="app:"+app+":"+await digest(session);
  if(!await store.transaction(async tx=>validDevice(tx,await tx.get(key)))) return error(401,"Open this app from Media Dock");
  const unavailable=await availability();
  if(unavailable)return unavailable;
  const raw=await request.json();
  if(!raw || !METHODS.has(raw.method)||!safePath(raw.path)||typeof raw.body!=="string"||raw.body.length>1400000) return error(400,"Invalid request");
  const ws=host.ctx.getWebSockets().find(s=>s.readyState===1);
  if(!ws) return error(503,"Home server offline");
  if(host.pending.size>=24) return error(503,"Relay busy");
  const reqId=randomToken();
  const result=await new Promise(resolve=>{
    const timer=setTimeout(()=>{host.pending.delete(reqId);resolve(null);},20000);
    host.pending.set(reqId,{ws,resolve,timer});
    try{ws.send(JSON.stringify({type:"http",id:reqId,app,origin:origins[app],method:raw.method,path:raw.path,body:raw.body,headers:filterRequestHeaders(raw.headers)}));}
    catch{clearTimeout(timer);host.pending.delete(reqId);resolve(null);}
  });
  if(!result) return error(504,"Home application did not respond");
  // Revocation also invalidates requests that were in flight.
  if(!await store.transaction(async tx=>validDevice(tx,await tx.get(key)))) return error(401,"Session revoked");
  return upstreamResponse(result,origins[app],catalog[app].port,raw.path,raw.method);
}
export function filterRequestHeaders(input) {
  const output={};
  if(!input || typeof input!=="object") return output;
  for(const [name,value] of Object.entries(input)){
    const n=name.toLowerCase();
    if(!REQ.has(n)||typeof value!=="string"||value.length>16384||/[\r\n]/.test(value))continue;
    output[n]=n==="cookie"?stripRelayCookies(value):value;
  }
  return output;
}
export function acceptResponse(host, ws, message) {
  const pending=host.pending.get(message.id);
  if(!pending || pending.ws!==ws) return;
  clearTimeout(pending.timer);host.pending.delete(message.id);pending.resolve(message);
}
export function upstreamResponse(result, origin, port, path, method) {
  try{
    if(!Number.isInteger(result.status)||result.status<200||result.status>599||!Array.isArray(result.headers)||typeof result.body!=="string"||result.body.length>7100000)throw Error();
    const h=new Headers(responseHeaders);
    // no-referrer causes browsers to send Origin: null on native form POSTs.
    // Keep same-origin metadata while suppressing cross-origin referrers.
    h.set("Referrer-Policy","same-origin");
    for(const pair of result.headers){
      if(!Array.isArray(pair)||pair.length!==2)continue;
      const [name,value]=pair,n=String(name).toLowerCase();
      if(!RES.has(n)||typeof value!=="string"||/[\r\n]/.test(value))continue;
      if(n==="set-cookie"){const c=cleanCookie(value);if(c)h.append(n,c);}
      else if(n==="location"){const loc=safeLocation(value,origin,port,path);if(!loc)return error(502,"External redirect blocked");h.set(n,new URL(loc,origin).href);}
      else h.append(n,value);
    }
    // Keep app execution within its dedicated origin. Do not allow service workers.
    h.append("Content-Security-Policy","connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'; worker-src 'none'; object-src 'none'");
    const body=Uint8Array.from(atob(result.body),c=>c.charCodeAt(0));
    if(body.length>MAX_BODY)throw Error();
    return new Response(method==="HEAD"||[204,205,304].includes(result.status)?null:body,{status:result.status,headers:h});
  }catch{return error(502,"Invalid application response");}
}
