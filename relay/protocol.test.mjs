import test from "node:test";
import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
import {randomToken,digest,parseRoute,readCookie,sanitizeSnapshot} from "./protocol.mjs";
if (!globalThis.crypto) globalThis.crypto = webcrypto;
test("host identifiers are SHA-256 and routes are strict", async () => {
  const token=randomToken(), id=await digest(token);
  assert.match(token,/^[a-f0-9]{64}$/);
  assert.equal(await digest("abc"),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  assert.deepEqual(parseRoute("/h/"+id+"/status"),{id,action:"status"});
  assert.equal(parseRoute("/h/"+id+"/proxy"),null);
  assert.equal(parseRoute("/h/"+id+"/status/extra"),null);
});
test("snapshot discards arbitrary data and rejects invalid values",()=>{
  assert.deepEqual(sanitizeSnapshot([{name:"Radarr",reachable:true,secret:"hidden"}]),[{name:"Radarr",reachable:true}]);
  assert.throws(()=>sanitizeSnapshot([{name:"X",reachable:"yes"}]));
  assert.throws(()=>sanitizeSnapshot(Array(65).fill({name:"X",reachable:true})));
});
test("cookie names must match exactly and duplicates fail closed",()=>{
  assert.equal(readCookie("a=1; md=abc","md"),"abc");
  assert.equal(readCookie("md=abc; md=def","md"),"");
  assert.equal(readCookie("xmd=abc","md"),"");
});
