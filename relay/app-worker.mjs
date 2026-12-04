import {APP_NAMES, catalog, APP_COOKIE, error, safeBrowserRequest, safePath, stripRelayCookies} from "./native.mjs";
import {TOKEN, readCookie, randomToken} from "./protocol.mjs";
const MAX_REQUEST=1024*1024;
function connectPage(app){
  const nonce=randomToken();
  return new Response('<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><title>Media Dock</title><p id="msg">Opening application…</p><script nonce="'+nonce+'">async function go(){const t=location.hash.slice(1);history.replaceState(null,"",location.pathname);try{const r=await fetch("/_md/exchange",{method:"POST",body:t});if(!r.ok)throw Error();location.replace('+JSON.stringify(catalog[app].entry||"/")+');}catch{document.getElementById("msg").textContent="Return to Media Dock and reopen this application.";}}go();</script>',{headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'none'; script-src 'nonce-"+nonce+"'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"}});
}
async function limitedBody(request) {
  if(!request.body) return new Uint8Array();
  const reader=request.body.getReader();let total=0;const chunks=[];
  while(true){const {value,done}=await reader.read();if(done)break;total+=value.length;if(total>MAX_REQUEST){await reader.cancel();throw Error("Request too large");}chunks.push(value);}
  const out=new Uint8Array(total);let pos=0;for(const c of chunks){out.set(c,pos);pos+=c.length;}return out;
}
function base64(data){let s="";for(let i=0;i<data.length;i+=8192)s+=String.fromCharCode(...data.subarray(i,i+8192));return btoa(s);}
export default {async fetch(request,env){
  const u=new URL(request.url), app=env.APP, id=env.NATIVE_HOST_ID;
  if(!APP_NAMES.includes(app)||!TOKEN.test(id||"")||u.origin!==env.APP_ORIGIN)return error(404,"Not found");
  const stub=env.HOSTS.get(env.HOSTS.idFromName(id));
  const internal={"X-MD-App":app,"X-MD-Host":id};
  if(u.pathname==="/_md/connect"&&request.method==="GET")return connectPage(app);
  if(u.pathname==="/_md/exchange"&&request.method==="POST"){
    if(request.headers.get("Origin")!==u.origin)return error(403,"Forbidden");
    let body;try{body=await limitedBody(request);}catch{return error(413,"Request too large");}
    return stub.fetch("https://md-internal.invalid/exchange",{method:"POST",redirect:"manual",headers:internal,body});
  }
  if(!safeBrowserRequest(request))return error(403,"Request blocked: browser origin or method");
  if(!safePath(u.pathname+u.search))return error(403,"Request blocked: application path");
  if(request.headers.get("Service-Worker")==="script"||request.headers.get("Sec-Fetch-Dest")==="serviceworker")return error(403,"Service workers disabled");
  const session=readCookie(request.headers.get("Cookie"),APP_COOKIE);
  if(!TOKEN.test(session))return error(401,"Open this application from Media Dock");
  let body;try{body=await limitedBody(request);}catch{return error(413,"Request too large");}
  const headers=Object.fromEntries(request.headers);
  headers.cookie=stripRelayCookies(headers.cookie);
  return stub.fetch("https://md-internal.invalid/request",{method:"POST",redirect:"manual",headers:{...internal,"X-MD-Session":session,"Content-Type":"application/json"},body:JSON.stringify({method:request.method,path:u.pathname+u.search,headers,body:base64(body)})});
}};
