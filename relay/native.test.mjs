import test from "node:test";
import assert from "node:assert/strict";
import {appOrigins,canLaunch,APP_NAMES,catalog,safePath,safeBrowserRequest,stripRelayCookies,cleanCookie,safeLocation,filterRequestHeaders,upstreamResponse} from "./native.mjs";
const id="a".repeat(64);
test("dedicated origins only for explicitly selected host",()=>{
 const env={NATIVE_HOST_ID:id,NATIVE_SUBDOMAIN:"mediadock"};
 assert.equal(appOrigins(env,id).radarr,"https://media-dock-radarr.mediadock.workers.dev");
 assert.deepEqual(appOrigins(env,"b".repeat(64)),{});
 assert.deepEqual(appOrigins({},id),{});
});
test("only local relative application paths",()=>{
 for(const p of ["//evil.test/","/../x","/x/%2e%2e/y","/%2f/x","/_md/connect","/x\\a","/x#y"])assert.equal(safePath(p),false,p);
 assert.equal(safePath("/api/v3/movie?x=1"),true);
});
test("cross-origin and upgrades rejected",()=>{
 const origin="https://app.example";
 assert.equal(safeBrowserRequest(new Request(origin+"/api",{method:"POST",headers:{Origin:"https://evil.example"}})),false);
 assert.equal(safeBrowserRequest(new Request(origin+"/api",{method:"POST",headers:{Origin:origin}})),true);
 assert.equal(safeBrowserRequest(new Request(origin+"/api",{headers:{"Sec-Fetch-Site":"same-site"}})),false);
 assert.equal(safeBrowserRequest(new Request(origin+"/api",{headers:{Upgrade:"websocket"}})),false);
});
test("relay cookie never reaches app and app cannot set reserved or domain cookies",()=>{
 assert.equal(stripRelayCookies("__Host-md-app=secret; native=ok"),"native=ok");
 assert.equal(cleanCookie("__Host-md-app=bad"),null);
 assert.equal(cleanCookie("native=1; Domain=example.com; Path=/; HttpOnly; SameSite=None"),"native=1; Path=/; HttpOnly; Secure; SameSite=Strict");
 assert.deepEqual(filterRequestHeaders({Cookie:"__Host-md-app=secret; n=1",Host:"evil",Authorization:"Basic abc"}),{cookie:"n=1",authorization:"Basic abc"});
});
test("only redirects to same native application",()=>{
 assert.equal(safeLocation("https://evil.example/a","https://app.example",7878),null);
 assert.equal(safeLocation("https://app.example//evil.example/a","https://app.example",7878),null);
 assert.equal(safeLocation("http://127.0.0.1:7878/login","https://app.example",7878),"/login");
 assert.equal(safeLocation("http://127.0.0.1:8989/login","https://app.example",7878),null);
 assert.equal(safeLocation("login","https://app.example",7878,"/a/b"),"/a/login");
});
test("upstream headers bounded and relay cookie blocked",async()=>{
 const r=upstreamResponse({status:200,headers:[["Set-Cookie","__Host-md-app=bad"],["Content-Type","text/plain"],["Access-Control-Allow-Origin","*"]],body:btoa("ok")},"https://app.example",7878,"/","GET");
 assert.equal(await r.text(),"ok");assert.equal(r.headers.get("Set-Cookie"),null);
 assert.equal(r.headers.get("Access-Control-Allow-Origin"),null);
 assert.match(r.headers.get("Content-Security-Policy"),/worker-src 'none'/);
});

test("native login redirects point to the public application origin",()=>{
 const r=upstreamResponse({status:302,headers:[["Location","http://127.0.0.1:7878/login?returnUrl=%2F"]],body:""},"https://app.example",7878,"/","GET");
 assert.equal(r.status,302);
 assert.equal(r.headers.get("Location"),"https://app.example/login?returnUrl=%2F");
});

test("native forms retain same-origin metadata without allowing null or cross-site origins",()=>{
 const origin="https://app.example";
 const response=upstreamResponse({status:200,headers:[["Content-Type","text/html"]],body:""},origin,7878,"/login","GET");
 assert.equal(response.headers.get("Referrer-Policy"),"same-origin");
 for(const value of ["null","https://evil.example"])assert.equal(safeBrowserRequest(new Request(origin+"/login",{method:"POST",headers:{Origin:value,"Sec-Fetch-Site":"same-origin"}})),false);
 assert.equal(safeBrowserRequest(new Request(origin+"/login",{method:"POST",headers:{Origin:origin,"Sec-Fetch-Site":"same-origin"}})),true);
});

test("all catalog applications have separate origins and require advertised opt-in",()=>{
 const apps=appOrigins({NATIVE_HOST_ID:id,NATIVE_SUBDOMAIN:"mediadock"},id);
 assert.equal(APP_NAMES.length,14);
 assert.equal(new Set(Object.values(apps)).size,14);
 assert.equal(catalog.romm.port,8095);
 assert.equal(canLaunch({services:[{name:"ROMM",reachable:true}]},apps,"romm"),false);
 assert.equal(canLaunch({services:[{name:"ROMM",reachable:true,native:"romm"}]},apps,"romm"),true);
 assert.equal(canLaunch({services:[{name:"ROMM",reachable:false,native:"romm"}]},apps,"romm"),false);
 assert.equal(canLaunch({services:[{name:"Unknown",reachable:true,native:"unknown"}]},apps,"unknown"),false);
});
