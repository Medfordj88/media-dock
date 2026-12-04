import test from "node:test";
import assert from "node:assert/strict";
import {deviceLabel,activeDevice,parseRoute} from "./protocol.mjs";
test("device labels are bounded and stripped of control characters",()=>{
 assert.equal(deviceLabel(" Phone\n"),"Phone");
 assert.equal(deviceLabel(""),"Paired device");
 assert.equal(deviceLabel("x".repeat(100)).length,60);
});
test("expired or revoked-generation devices are inactive",()=>{
 assert.equal(activeDevice({generation:"a",expires:100},"a",99),true);
 assert.equal(activeDevice({generation:"a",expires:100},"a",100),false);
 assert.equal(activeDevice({generation:"a",expires:100},"b",99),false);
 assert.equal(activeDevice(null,"a",0),false);
});
test("device management routes are recognized",()=>{
 const id="a".repeat(64);
 for(const action of ["devices","revoke-device"])assert.deepEqual(parseRoute("/h/"+id+"/"+action),{id,action});
});
