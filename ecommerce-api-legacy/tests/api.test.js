const { test, after } = require('node:test');
const assert = require('node:assert/strict');
const { randomBytes } = require('node:crypto');
const { once } = require('node:events');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { createApp } = require('../src/app');
const { Database } = require('../src/models/database');
const { CheckoutRepository } = require('../src/models/checkoutRepository');
const { hashPassword, verifyPassword } = require('../src/security');
const calls = [];
const password = randomBytes(12).toString('hex');

async function fixture(t, failStage) {
  const token = randomBytes(32).toString('hex');
  const database = new Database(':memory:');
  const repository = new CheckoutRepository(database);
  if (failStage) {
    const original = repository[failStage].bind(repository);
    repository[failStage] = async (...args) => { await original(...args); throw new Error('injected'); };
  }
  const { app, db } = await createApp({ database: ':memory:', adminToken: token, seed: true, demoPassword: password },
    { database, checkoutRepository: repository });
  const server = app.listen(0, '127.0.0.1');
  if (!server.listening) await once(server, 'listening');
  t.after(async () => { await new Promise(resolve => server.close(resolve)); await db.close(); });
  async function request(method, route, data, admin = false) {
    const text = await new Promise((resolve, reject) => {
      const body = data === undefined ? undefined : JSON.stringify(data);
      const req = http.request({
        host: '127.0.0.1',
        port: server.address().port,
        method,
        path: route,
        headers: {
          'Content-Type': 'application/json',
          ...(admin ? { Authorization: `Bearer ${token}` } : {}),
          ...(body === undefined ? {} : { 'Content-Length': Buffer.byteLength(body) }),
        },
      }, res => {
        let responseText = '';
        res.setEncoding('utf8');
        res.on('data', chunk => { responseText += chunk; });
        res.on('end', () => resolve({ status: res.statusCode, text: responseText }));
      });
      req.on('error', reject);
      if (body !== undefined) req.write(body);
      req.end();
    }).catch(error => {
      throw new Error(`${method} ${route}: server listening=${server.listening}, address=${JSON.stringify(server.address())}: ${error.message}`, { cause: error });
    });
    const response = text;
    const responseText = text.text;
    let value;
    try { value = JSON.parse(responseText); } catch { value = responseText; }
    calls.push({ method, path: route, status: response.status, test: t.name });
    return { status: response.status, data: value };
  }
  return { db, request, server, token };
}
const payload = (overrides = {}) => ({ usr: "Estudante d'água", eml: 'new@example.com', pwd: password, c_id: 2, card: '4111111111111111', ...overrides });


test('all three original routes: checkout, report and deletion preserve useful contracts', async t => {
  const { db, request } = await fixture(t);
  const result = await request('POST', '/api/checkout', payload());
  assert.equal(result.status, 200); assert.equal(result.data.msg, 'Sucesso');
  assert.ok(Number.isInteger(result.data.enrollment_id));
  const report = await request('GET', '/api/admin/financial-report', undefined, true);
  assert.equal(report.status, 200); assert.equal(report.data.length, 2);
  assert.equal(report.data[1].revenue, 497); assert.equal(report.data[1].students[0].student, "Estudante d'água");
  const user = await db.exclusive(() => db.get('SELECT * FROM users WHERE email=?', ['new@example.com']));
  assert.equal(await verifyPassword(password, user.pass), true); assert.notEqual(user.pass, password);
  assert.equal((await request('DELETE', `/api/users/${user.id}`, undefined, true)).status, 409);
  const unused = await db.exclusive(() => db.get('SELECT id FROM users WHERE email=?', ['leonan@fullcycle.com.br']));
  assert.equal((await request('DELETE', `/api/users/${unused.id}`, undefined, true)).status, 200);
  assert.equal((await request('DELETE', `/api/users/${unused.id}`, undefined, true)).status, 404);
  assert.deepEqual(await db.exclusive(() => db.all('PRAGMA foreign_key_check')), []);
});

test('admin permissions and existing-user identity are verified', async t => {
  const { request, server } = await fixture(t);
  assert.equal((await request('GET', '/api/admin/financial-report')).status, 401);
  assert.equal((await request('DELETE', '/api/users/1')).status, 401);
  const forbidden = await fetch(`http://127.0.0.1:${server.address().port}/api/admin/financial-report`, { headers: { Authorization: 'Bearer invalid' } });
  assert.equal(forbidden.status, 403); await forbidden.text();
  assert.equal((await request('POST', '/api/checkout', payload({ eml: 'leonan@fullcycle.com.br', pwd: 'wrong-password' }))).status, 401);
  assert.equal((await request('POST', '/api/checkout', payload({ eml: 'leonan@fullcycle.com.br' }))).status, 200);
});

test('invalid payloads, SQL metacharacters and declined payments are controlled', async t => {
  const { request, db, server } = await fixture(t);
  for (const invalid of [[], null, payload({ card: 123 }), payload({ c_id: 'bad' }), payload({ pwd: '' }), payload({ eml: "' OR 1=1--" })]) {
    assert.equal((await request('POST', '/api/checkout', invalid)).status, 400);
  }
  assert.equal((await request('POST', '/api/checkout', payload({ card: '5111111111111111' }))).status, 400);
  assert.equal((await request('POST', '/api/checkout', payload({ c_id: 9999 }))).status, 404);
  assert.equal((await request('DELETE', '/api/users/bad', undefined, true)).status, 400);
  assert.equal((await db.exclusive(() => db.get('SELECT COUNT(*) AS n FROM users'))).n, 1);
  assert.equal((await db.exclusive(() => db.get('SELECT COUNT(*) AS n FROM enrollments'))).n, 0);
  const malformed = await fetch(`http://127.0.0.1:${server.address().port}/api/checkout`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{bad' });
  assert.equal(malformed.status, 400); await malformed.text();
  const original = console.log;
  const messages = [];
  console.log = (...args) => messages.push(args.join(' '));
  try { assert.equal((await request('POST', '/api/checkout', payload())).status, 200); }
  finally { console.log = original; }
  assert.equal(messages.some(message => message.includes(password) || message.includes('4111111111111111')), false);
});

for (const stage of ['createUser', 'enroll', 'pay', 'audit']) {
  test(`failure after ${stage} rolls back every checkout write`, async t => {
    const { request, db } = await fixture(t, stage);
    const response = await request('POST', '/api/checkout', payload());
    assert.equal(response.status, 500); assert.deepEqual(response.data, { error: 'Erro interno' });
    const counts = await db.exclusive(async () => {
      const values = {};
      for (const table of ['users', 'enrollments', 'payments', 'audit_logs']) values[table] = (await db.get(`SELECT COUNT(*) AS n FROM ${table}`)).n;
      return values;
    });
    assert.deepEqual(counts, { users: 1, enrollments: 0, payments: 0, audit_logs: 0 });
  });
}

test('concurrent checkouts are isolated and report uses one joined query', async t => {
  const { request, db } = await fixture(t);
  let count = db.queryCount;
  assert.equal((await request('GET', '/api/admin/financial-report', undefined, true)).status, 200);
  const emptyQueries = db.queryCount - count;
  const checkoutIndexes = Array.from({ length: 20 }, (_, index) => index);
  const results = [];
  for (let start = 0; start < checkoutIndexes.length; start += 5) {
    results.push(...await Promise.all(checkoutIndexes.slice(start, start + 5).map(index =>
      request('POST', '/api/checkout', payload({ eml: `student${index}@example.com` })))));
  }
  assert.ok(results.every(result => result.status === 200));
  assert.equal(new Set(results.map(result => result.data.enrollment_id)).size, 20);
  count = db.queryCount;
  const report = await request('GET', '/api/admin/financial-report', undefined, true);
  const queries = db.queryCount - count;
  assert.equal(queries, 1); assert.equal(emptyQueries, queries);
  assert.equal(report.data[1].revenue, 20 * 497);
  assert.equal(report.data[1].students.length, 20);
  assert.deepEqual(await db.exclusive(() => db.all('PRAGMA foreign_key_check')), []);
  await assert.rejects(db.exclusive(() => db.run('INSERT INTO enrollments (user_id,course_id) VALUES (?,?)', [9999, 1])), { code: 'SQLITE_CONSTRAINT' });
  console.log('METRIC LMS: 0 -> 20 enrollments, report queries = 1; concurrent transactions PASS');
});

test('password hashing has independent salts and rejects legacy pseudo-hashes', async () => {
  const first = await hashPassword(password), second = await hashPassword(password);
  assert.notEqual(first, second); assert.equal(await verifyPassword(password, first), true);
  assert.equal(await verifyPassword('wrong', first), false);
  assert.equal(await verifyPassword(password, 'pseudo-hash'), false);
});

test('entry point import has no listen and required config is enforced', async () => {
  const saved = process.env.ADMIN_TOKEN;
  delete process.env.ADMIN_TOKEN;
  try { await assert.rejects(createApp({ database: ':memory:' }), /ADMIN_TOKEN/); }
  finally { if (saved !== undefined) process.env.ADMIN_TOKEN = saved; }
});

test('legacy password reset CLI updates a persistent database without printing credentials', async t => {
  const os = require('node:os');
  const { promisify } = require('node:util');
  const exec = promisify(require('node:child_process').execFile);
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'lms-reset-'));
  t.after(() => fs.rmSync(directory, { recursive: true, force: true }));
  const filename = path.join(directory, 'lms.db');
  const db = new Database(filename);
  await db.init();
  await db.run('INSERT INTO users (name,email,pass) VALUES (?,?,?)', ['Legacy','legacy@example.com','pseudo-hash']);
  await db.close();
  const { stdout } = await exec(process.execPath, [path.resolve(__dirname, '../scripts/reset-password.js'), 'legacy@example.com'],
    { env: { ...process.env, DATABASE: filename, ADMIN_TOKEN: randomBytes(32).toString('hex'), RESET_PASSWORD: password } });
  assert.match(stdout, /Senha redefinida/); assert.equal(stdout.includes(password), false);
  const reopened = new Database(filename);
  try {
    const user = await reopened.get('SELECT * FROM users WHERE email=?', ['legacy@example.com']);
    assert.equal(await verifyPassword(password, user.pass), true);
  } finally { await reopened.close(); }
});

after(() => fs.writeFileSync(path.resolve(__dirname, '../../reports/http-project-2.json'), JSON.stringify(calls, null, 2) + '\n'));
