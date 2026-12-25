'use strict';
/* Runs the ServiceNow scripts with stand-in Class and record objects. */
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const folder = path.join(__dirname, '..', 'servicenow');
const include = fs.readFileSync(path.join(folder, 'ScmTriage.script_include.js'), 'utf8');
const rule = fs.readFileSync(path.join(folder, 'business_rule.js'), 'utf8');

function record(values) {
  const fields = { ...values };
  return { fields, work_notes: '', getValue: (k) => fields[k] ?? null, setValue: (k, v) => { fields[k] = v; } };
}

function run(values) {
  const sandbox = { Class: { create: () => function () { this.initialize.apply(this, arguments); } },
    current: record(values), previous: null };
  vm.createContext(sandbox);
  vm.runInContext(include, sandbox);
  vm.runInContext(rule, sandbox);
  return sandbox.current;
}

test('the business rule fills the route, confidence and note', () => {
  const current = run({ short_description: 'Every night copy new vendors into the warehouse system' });
  assert.equal(current.fields.u_route, 'automation');
  assert.ok(Number(current.fields.u_confidence) > 0.5);
  assert.match(current.work_notes, /runs on a schedule/);
});

test('a request with personal data is marked for governance review', () => {
  const current = run({ short_description: 'Report on salary', description: 'by employee' });
  assert.equal(current.fields.u_governance_review, 'true');
});

test('an empty record is sent to a person', () => {
  assert.equal(run({}).fields.u_route, 'needs review');
});

test('the server scripts use no syntax newer than ES5', () => {
  for (const source of [include, rule]) {
    const code = source.replace(/\/\/.*$/gm, '').replace(/"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'/g, '""');
    assert.doesNotMatch(code, /=>|\b(?:const|let)\b|`/);
  }
});
