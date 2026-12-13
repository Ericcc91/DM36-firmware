// SPDX-License-Identifier: MIT
import test from "node:test";
import assert from "node:assert/strict";
import { t3System as t } from "../static/js/codeplug/mode_t3.js";

test("Capacity Plus flags default off and round-trip independently of Tier III", () => {
	const f = t.newFields();
	assert.equal(f.capPlus, false);
	assert.equal(f.capPlusTx, false);
	for (const key of ["capPlus", "capPlusTx"])
		assert.equal(t.fields().find(field => field.key === key).type, "bool");
	const raw = t.encode(f, new Uint8Array());
	raw[6] |= 0x80;
	const orig = raw.slice();
	const rx = t.encode({...f, capPlus:true}, raw);
	assert.equal(rx[6], 0xc0);
	assert.equal(t.decode(rx).capPlusTx, false);
	const tx = t.encode({...f, capPlus:true, capPlusTx:true}, rx);
	assert.equal(tx[6], 0xc8);
	assert.equal(t.decode(tx).capPlusTx, true);
	assert.deepEqual(t.encode(f, tx), orig);
});

test("group PTT requires system TX, a per-system ID, and explicit repeater pairs", () => {
	const r = {cls:0, chan:1, control:true, rxHz:440000000, txHz:435000000};
	function problems(sys={}, opts={}, entries=[r]) {
		const errors = [];
		t.validate({tx:true, ownId:4, ...sys}, {...t.newFields(), capPlus:true, capPlusTx:true, ...opts},
			entries, {err:(_,code) => errors.push(code), warn:() => {}});
		return errors;
	}
	assert.deepEqual(problems(), []);
	assert.deepEqual(problems({tx:false, ownId:0}, {capPlusTx:false}, [{...r,txHz:0}]), []);
	assert.ok(problems({tx:false}).length);
	assert.ok(problems({}, {capPlus:false}).length);
	assert.ok(problems({ownId:65536}).length);
	assert.ok(problems({ownId:0}).length);
	assert.ok(problems({}, {}, [{...r,txHz:0}]).length);
	assert.ok(problems({}, {}, [{...r,chan:9}]).length);
	assert.ok(problems({}, {}, [r,r]).length);
	assert.ok(problems({}, {}, [{...r,control:false}]).length);
});
