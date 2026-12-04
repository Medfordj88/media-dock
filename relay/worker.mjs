import { DurableObject } from "cloudflare:workers";
import { appOrigins, nativeFetch, makeGrant, acceptResponse, canLaunch } from "./native.mjs";
import { TOKEN, PAIR_TTL, SESSION_TTL, STALE, randomToken, digest, sanitizeSnapshot, readCookie, parseRoute, deviceLabel, activeDevice } from "./protocol.mjs";

const headers = {"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
  "Referrer-Policy":"no-referrer", "X-Frame-Options":"DENY"};
const json = (value, status=200, extra={}) => new Response(JSON.stringify(value), {
  status, headers: {...headers, "Content-Type":"application/json", ...extra}
});
const denied = () => json({error:"Unauthorized"}, 401);
const cookieName = id => "__Host-md-" + id;
const cookie = (id, token) => cookieName(id) + "=" + token +
  "; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=" + Math.floor(SESSION_TTL/1000);

export default {
  async fetch(request, env) {
    const route = parseRoute(new URL(request.url).pathname);
    if (!route) return json({error:"Not found"}, 404);
    return env.HOSTS.get(env.HOSTS.idFromName(route.id)).fetch(request);
  }
};

export class Host extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.ctx = ctx;
    this.env = env;
    this.pending = new Map();
  }
  async fetch(request) {
    const url = new URL(request.url);
    // Internal routes are reachable only via a bound app Worker, not the public router.
    if (url.hostname === "md-internal.invalid") return nativeFetch(this, request);
    const route = parseRoute(url.pathname);
    if (!route) return json({error:"Not found"},404);
    const {id, action} = route;
    const store = this.ctx.storage;
    const method = request.method;
    if (["agent","pair","revoke","devices","revoke-device"].includes(action)) {
      const token = (request.headers.get("Authorization") || "").replace(/^Bearer /, "");
      if (!TOKEN.test(token) || await digest(token) !== id) return denied();
      if (action === "agent" && method === "GET") {
        if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") return json({error:"Upgrade required"},426);
        for (const socket of this.ctx.getWebSockets()) socket.close(1000, "Replaced");
        const pair = new WebSocketPair();
        this.ctx.acceptWebSocket(pair[1]);
        return new Response(null, {status:101, webSocket:pair[0]});
      }
      if (action === "pair" && method === "POST") {
        const token = randomToken();
        const name=deviceLabel(await smallText(request));
        await store.put("pair", {hash:await digest(token), expires:Date.now()+PAIR_TTL, name});
        return json({url:url.origin+"/h/"+id+"/dashboard#"+token});
      }
      if (action === "devices" && method === "POST") {
        const devices=await store.transaction(async tx=>{
          const generation=await tx.get("generation")||"initial", now=Date.now();
          const out=[];
          for(const [key,value] of await tx.list({prefix:"device:"})){
            if(activeDevice(value,generation,now))out.push({id:key.slice(7),name:deviceLabel(value.name),created:value.created||null,expires:value.expires});
            else await tx.delete(key);
          }
          return out;
        });
        return json({devices});
      }
      if (action === "revoke-device" && method === "POST") {
        const device=await smallText(request);
        if(!TOKEN.test(device))return json({error:"Invalid device"},400);
        await store.delete("device:"+device);
        return json({ok:true});
      }
      if (action === "revoke" && method === "POST") {
        // A single generation invalidates all outstanding device cookies and pairing links.
        await store.transaction(async tx => {
          await tx.put("generation", randomToken());
          await tx.delete("pair");
        });
        return json({ok:true});
      }
      return json({error:"Method not allowed"},405);
    }
    if (action === "exchange" && method === "POST") {
      if (request.headers.get("Origin") !== url.origin) return denied();
      const token = (await request.text()).trim();
      if (!TOKEN.test(token)) return denied();
      const hash = await digest(token);
      const session = randomToken(), sessionHash = await digest(session);
      const accepted = await store.transaction(async tx => {
        const pair = await tx.get("pair");
        if (!pair || pair.expires <= Date.now() || pair.hash !== hash) return false;
        const generation = await tx.get("generation") || "initial";
        const sessions = await tx.list({prefix:"device:"});
        let active = 0;
        for (const [key, value] of sessions) {
          if (value.expires <= Date.now() || value.generation !== generation) await tx.delete(key);
          else active++;
        }
        if (active >= 16) return false;
        await tx.delete("pair");
        await tx.put("device:"+sessionHash, {generation, name:deviceLabel(pair.name), created:Date.now(), expires:Date.now()+SESSION_TTL});
        return true;
      });
      return accepted ? json({ok:true},200,{"Set-Cookie":cookie(id,session)}) : denied();
    }
    if (action === "dashboard" && method === "GET") return dashboard(id);
    if ((action === "status" && method === "GET") || (action === "launch" && method === "POST")) {
      const token = readCookie(request.headers.get("Cookie"), cookieName(id));
      if (!TOKEN.test(token)) return denied();
      const key = "device:"+await digest(token);
      const authorized = await store.transaction(async tx => {
        const session = await tx.get(key);
        const generation = await tx.get("generation") || "initial";
        return session && session.generation === generation && session.expires > Date.now() ? session : null;
      });
      if (!authorized) return denied();
      const apps = appOrigins(this.env, id);
      const snapshot = await store.get("snapshot");
      const online = !!snapshot && Date.now()-snapshot.time < STALE &&
        this.ctx.getWebSockets().some(s => s.readyState === 1);
      if (action === "launch") {
        if (request.headers.get("Origin") !== url.origin) return denied();
        const app = await smallText(request);
        if (!online || !canLaunch(snapshot,apps,app)) return denied();
        return makeGrant(this, app, apps[app], key, authorized);
      }
      return json({online, services:online ? snapshot.services.map(s => ({name:s.name,reachable:s.reachable,open:canLaunch({services:[s]},apps,s.native),app:s.native||null})) : []});
    }
    return json({error:"Not found"},404);
  }
  async webSocketMessage(ws, message) {
    try {
      if (typeof message !== "string" || message.length > 7500000) throw new Error("Invalid message");
      const value = JSON.parse(message);
      if (value && value.type === "http-result") { acceptResponse(this, ws, value); return; }
      if (message.length > 16384) throw new Error("Invalid snapshot");
      const services = sanitizeSnapshot(value);
      await this.ctx.storage.put("snapshot", {time:Date.now(), services});
    } catch {
      ws.close(1008,"Invalid snapshot");
    }
  }
  webSocketClose(ws, code, reason) { ws.close(code, reason); }
  webSocketError(ws) { ws.close(1011,"Connection error"); }
}

async function smallText(request) {
  if(!request.body)return "";
  const reader=request.body.getReader();let size=0;const chunks=[];
  while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>256){await reader.cancel();return "";}chunks.push(value);}
  const bytes=new Uint8Array(size);let offset=0;
  for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
  return new TextDecoder().decode(bytes);
}
function dashboard(id) {
  const nonce = randomToken();
  const html = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<title>Media Dock</title><style>body{background:#151821;color:#e8eaf0;font:18px system-ui;margin:24px;max-width:650px}li{margin:8px 0}ul{padding:0;list-style:none}.card{box-sizing:border-box;display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%;padding:18px;background:#242a36;border:1px solid transparent;border-radius:9px;color:inherit;text-align:left;font:inherit}button.card{cursor:pointer;border-color:#435776}button.card:hover,button.card:focus-visible{background:#31425b;outline:2px solid #8eb6e9}button.card:disabled{opacity:.65}.arrow{font-size:22px;color:#a8c9f5}.muted{color:#a4adbd}</style>' +
    '<h1>Media Dock</h1><p id="state">Connecting…</p><ul id="services"></ul><script nonce="'+nonce+'">' +
    'const base="/h/'+id+'/";const state=document.getElementById("state"),list=document.getElementById("services");' +
    'async function refresh(){try{const r=await fetch(base+"status",{cache:"no-store"});list.replaceChildren();if(r.status===401){state.textContent="Pair this device from Media Dock.";return;}if(!r.ok)throw Error();const x=await r.json();state.textContent=x.online?"Home server connected":"Home server offline";for(const s of x.services){const li=document.createElement("li");const clickable=s.open&&s.reachable;const card=document.createElement(clickable?"button":"div");card.className="card";const title=document.createElement("span");title.textContent=s.name+" — "+(s.reachable?(clickable?"Reachable":"Reachable · status only"):"Offline");card.append(title);if(clickable){card.type="button";card.setAttribute("aria-label","Open "+s.name);const arrow=document.createElement("span");arrow.className="arrow";arrow.textContent="›";arrow.setAttribute("aria-hidden","true");card.append(arrow);card.onclick=async()=>{card.disabled=true;try{const r=await fetch(base+"launch",{method:"POST",body:s.app});if(!r.ok)throw Error();location.assign((await r.json()).url);}catch{state.textContent="Unable to open application";card.disabled=false;}};}li.append(card);list.append(li);}}catch{state.textContent="Relay unavailable";list.replaceChildren();}}' +
    'async function start(){const token=location.hash.slice(1);if(token){history.replaceState(null,"",location.pathname);try{const r=await fetch(base+"exchange",{method:"POST",body:token});if(!r.ok){state.textContent="Pairing expired or already used.";return;}}catch{state.textContent="Pairing unavailable.";return;}}await refresh();setInterval(refresh,15000);}start();</script></html>';
  return new Response(html,{headers:{...headers,"Content-Type":"text/html; charset=utf-8",
    "Content-Security-Policy":"default-src 'none'; script-src 'nonce-"+nonce+"'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}});
}
