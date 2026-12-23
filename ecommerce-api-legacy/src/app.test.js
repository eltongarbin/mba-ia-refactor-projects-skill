const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const { after, before, beforeEach, test } = require('node:test');
const { createApp } = require('./app');
const { createConfig } = require('./config');
const { Database } = require('./database');
const { createControllers } = require('./controllers');
const { verifyPassword } = require('./services');

let server;
let app;
let baseUrl;
let emailSequence = 0;

async function startApp(options = {}) {
    const createdApp = await createApp({
        config: {
            databasePath: ':memory:',
            seedDatabase: true,
            environment: 'test',
            ...options.config,
        },
        paymentProcessor: options.paymentProcessor,
    });
    const httpServer = createdApp.listen(0);
    await new Promise((resolve, reject) => {
        httpServer.once('listening', resolve);
        httpServer.once('error', reject);
    });
    const address = httpServer.address();
    return {
        app: createdApp,
        server: httpServer,
        baseUrl: `http://127.0.0.1:${address.port}`,
    };
}

function createFakePaymentProcessor(status = 'PAID') {
    return {
        async charge({ amount }) {
            return { status, amount };
        },
    };
}

function nextEmail(label = 'cliente') {
    emailSequence += 1;
    return `${label}-${emailSequence}@example.test`;
}

async function registerAccount({ targetBaseUrl = baseUrl, name = 'Cliente de teste', email } = {}) {
    const response = await fetch(`${targetBaseUrl}/api/register`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
            name,
            email: email || nextEmail(),
            password: 'senha-de-teste-123',
        }),
    });
    return { response, body: await response.json() };
}

async function loginAccount({ targetBaseUrl = baseUrl, email, password = 'senha-de-teste-123' }) {
    const response = await fetch(`${targetBaseUrl}/api/login`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ email, password }),
    });
    return { response, body: await response.json() };
}

function bearerHeaders(token) {
    return { authorization: `Bearer ${token}` };
}

async function postCheckout(payload, token, targetBaseUrl = baseUrl) {
    return fetch(`${targetBaseUrl}/api/checkout`, {
        method: 'POST',
        headers: {
            'content-type': 'application/json',
            ...(token ? bearerHeaders(token) : {}),
        },
        body: JSON.stringify(payload),
    });
}

function checkoutPayload(overrides = {}) {
    return {
        course_id: 1,
        card: '4111111111111111',
        ...overrides,
    };
}

async function closeApp(instance) {
    await new Promise((resolve) => instance.server.close(resolve));
    await instance.app.locals.database.close();
}

before(async () => {
    ({ app, server, baseUrl } = await startApp({
        paymentProcessor: createFakePaymentProcessor(),
    }));
});

after(async () => {
    if (server) await new Promise((resolve) => server.close(resolve));
    if (app) await app.locals.database.close();
});

beforeEach(async () => {
    await app.locals.database.withTransaction(async (db) => {
        await db.run('DELETE FROM auth_sessions');
        await db.run('DELETE FROM audit_logs');
        await db.run('DELETE FROM payments');
        await db.run('DELETE FROM enrollments');
        await db.run('DELETE FROM users');
    });
});

test('payment mode defaults to disabled and rejects unsupported values', () => {
    const previousMode = process.env.PAYMENT_MODE;
    delete process.env.PAYMENT_MODE;
    try {
        assert.equal(createConfig().paymentMode, 'disabled');
    } finally {
        if (previousMode === undefined) delete process.env.PAYMENT_MODE;
        else process.env.PAYMENT_MODE = previousMode;
    }

    assert.equal(
        createConfig({ paymentMode: 'demo', environment: 'test' }).paymentMode,
        'demo',
    );
    assert.throws(
        () => createConfig({ paymentMode: 'demo', environment: 'production' }),
        /só é permitido em desenvolvimento ou teste/,
    );
    assert.throws(
        () => createConfig({ paymentMode: 'demo' }),
        /só é permitido em desenvolvimento ou teste/,
    );
    assert.throws(() => createConfig({ paymentMode: 'live' }), /PAYMENT_MODE/);
});

test('health, registration, and login are public; protected routes reject anonymous requests', async () => {
    const health = await fetch(`${baseUrl}/api/health`);
    assert.equal(health.status, 200);
    assert.deepEqual(await health.json(), { status: 'ok' });

    assert.equal((await postCheckout(checkoutPayload())).status, 401);
    assert.equal((await fetch(`${baseUrl}/api/admin/financial-report`)).status, 401);
    assert.equal((await fetch(`${baseUrl}/api/users/1`, { method: 'DELETE' })).status, 401);
    assert.equal((await fetch(`${baseUrl}/api/not-a-public-route`)).status, 401);

    const registered = await registerAccount();
    assert.equal(registered.response.status, 201);
    assert.equal(registered.body.user.role, 'user');
    assert.equal(typeof registered.body.access_token, 'string');
    assert.equal('pass' in registered.body.user, false);

    const login = await loginAccount({ email: registered.body.user.email });
    assert.equal(login.response.status, 200);
    assert.equal(login.body.user.id, registered.body.user.id);
});

test('public authentication endpoints enforce a per-IP request limit', async () => {
    const limited = await startApp({
        config: { authRateLimitMax: 1, authRateLimitWindowMs: 60000 },
    });
    try {
        const first = await registerAccount({ targetBaseUrl: limited.baseUrl });
        assert.equal(first.response.status, 201);

        const blocked = await loginAccount({
            targetBaseUrl: limited.baseUrl,
            email: first.body.user.email,
        });
        assert.equal(blocked.response.status, 429);
        assert.match(blocked.response.headers.get('retry-after') || '', /^\d+$/);
        assert.deepEqual(blocked.body, {
            msg: 'Muitas tentativas. Tente novamente mais tarde',
        });
        assert.deepEqual(
            await limited.app.locals.database.get('SELECT COUNT(*) AS count FROM users'),
            { count: 1 },
        );
    } finally {
        await closeApp(limited);
    }
});

test('registration rejects role assignment and duplicate email without creating extra accounts', async () => {
    const email = nextEmail('mass-assignment');
    const elevated = await fetch(`${baseUrl}/api/register`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
            name: 'Tentativa de elevação',
            email,
            password: 'senha-de-teste-123',
            role: 'admin',
        }),
    });
    assert.equal(elevated.status, 400);

    const registered = await registerAccount({ email });
    assert.equal(registered.response.status, 201);
    assert.equal(registered.body.user.role, 'user');

    const duplicate = await registerAccount({ email });
    assert.equal(duplicate.response.status, 409);
    assert.deepEqual(await app.locals.database.get('SELECT COUNT(*) AS count FROM users'), { count: 1 });
});

test('existing user tables migrate to non-admin active accounts', async () => {
    const legacyDb = await Database.open(':memory:');
    await legacyDb.exec(`
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            pass TEXT NOT NULL
        )
    `);
    await legacyDb.run(
        'INSERT INTO users (name, email, pass) VALUES (?, ?, ?)',
        ['Conta antiga', nextEmail('legado'), 'legacy-hash-not-accepted'],
    );

    try {
        await createApp({
            db: legacyDb,
            config: { environment: 'test', paymentMode: 'disabled', seedDatabase: false },
        });
        const migratedUser = await legacyDb.get(
            'SELECT role, is_active FROM users LIMIT 1',
        );
        assert.deepEqual(migratedUser, { role: 'user', is_active: 1 });
        const sessionsTable = await legacyDb.get(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'auth_sessions'",
        );
        assert.equal(sessionsTable.name, 'auth_sessions');
    } finally {
        await legacyDb.close();
    }
});

test('sessions store only a digest, expire, and can be revoked by logout', async () => {
    const registered = await registerAccount();
    const token = registered.body.access_token;
    const digest = crypto.createHash('sha256').update(token, 'utf8').digest('hex');
    const session = await app.locals.database.get(
        'SELECT token_digest, expires_at, revoked_at FROM auth_sessions LIMIT 1',
    );
    assert.equal(session.token_digest, digest);
    assert.notEqual(session.token_digest, token);
    assert.match(session.token_digest, /^[0-9a-f]{64}$/);
    assert.ok(session.expires_at > Date.now());
    assert.equal(session.revoked_at, null);
    assert.equal((await fetch(`${baseUrl}/api/admin/financial-report`, {
        headers: bearerHeaders('A'.repeat(43)),
    })).status, 401);

    const logout = await fetch(`${baseUrl}/api/logout`, {
        method: 'POST',
        headers: bearerHeaders(token),
    });
    assert.equal(logout.status, 204);
    assert.equal((await fetch(`${baseUrl}/api/admin/financial-report`, {
        headers: bearerHeaders(token),
    })).status, 401);
    const revoked = await app.locals.database.get(
        'SELECT revoked_at FROM auth_sessions WHERE token_digest = ?',
        [digest],
    );
    assert.ok(Number.isInteger(revoked.revoked_at));

    const expiring = await registerAccount();
    const expiringDigest = crypto.createHash('sha256')
        .update(expiring.body.access_token, 'utf8')
        .digest('hex');
    await app.locals.database.run(
        'UPDATE auth_sessions SET expires_at = ? WHERE token_digest = ?',
        [Date.now() - 1, expiringDigest],
    );
    assert.equal((await postCheckout(checkoutPayload(), expiring.body.access_token)).status, 401);

    const inactive = await registerAccount();
    await app.locals.database.run(
        'UPDATE users SET is_active = 0 WHERE id = ?',
        [inactive.body.user.id],
    );
    assert.equal((await postCheckout(checkoutPayload(), inactive.body.access_token)).status, 401);
    const inactiveLogin = await loginAccount({ email: inactive.body.user.email });
    assert.equal(inactiveLogin.response.status, 401);
});

test('production boot keeps payments disabled and protects financial reports with current roles', async () => {
    assert.throws(
        () => createConfig({ paymentMode: 'demo', environment: 'production' }),
        /só é permitido em desenvolvimento ou teste/,
    );

    const production = await startApp({
        config: { environment: 'production', paymentMode: 'disabled' },
    });
    try {
        const anonymousReport = await fetch(
            `${production.baseUrl}/api/admin/financial-report?limit=1`,
        );
        assert.equal(anonymousReport.status, 401);

        const registered = await registerAccount({ targetBaseUrl: production.baseUrl });
        assert.equal(registered.response.status, 201);
        const token = registered.body.access_token;
        assert.equal((await fetch(`${production.baseUrl}/api/admin/financial-report`, {
            headers: bearerHeaders(token),
        })).status, 403);

        await production.app.locals.database.run(
            "UPDATE users SET role = 'admin' WHERE id = ?",
            [registered.body.user.id],
        );
        const adminReport = await fetch(`${production.baseUrl}/api/admin/financial-report`, {
            headers: bearerHeaders(token),
        });
        assert.equal(adminReport.status, 200);

        await production.app.locals.database.run(
            "UPDATE users SET role = 'user' WHERE id = ?",
            [registered.body.user.id],
        );
        assert.equal((await fetch(`${production.baseUrl}/api/admin/financial-report`, {
            headers: bearerHeaders(token),
        })).status, 403);

        const checkout = await postCheckout(
            checkoutPayload(),
            token,
            production.baseUrl,
        );
        assert.equal(checkout.status, 503);
    } finally {
        await closeApp(production);
    }
});

test('checkout fails closed when payment processing is not configured', async () => {
    const disabled = await startApp({ config: { paymentMode: 'disabled' } });
    try {
        assert.equal(disabled.app.locals.config.paymentMode, 'disabled');
        const registered = await registerAccount({ targetBaseUrl: disabled.baseUrl });
        const response = await postCheckout(
            checkoutPayload(),
            registered.body.access_token,
            disabled.baseUrl,
        );
        assert.equal(response.status, 503);
        assert.deepEqual(await response.json(), {
            msg: 'Processamento de pagamento não configurado',
        });

        for (const [table, expected] of [
            ['users', 1],
            ['auth_sessions', 1],
            ['enrollments', 0],
            ['payments', 0],
            ['audit_logs', 0],
        ]) {
            const row = await disabled.app.locals.database.get(
                `SELECT COUNT(*) AS count FROM ${table}`,
            );
            assert.equal(row.count, expected, `${table} should have ${expected} rows`);
        }
    } finally {
        await closeApp(disabled);
    }
});

test('demo payment processing requires explicit demo mode and binds enrollment to the session user', async () => {
    const demo = await startApp({ config: { paymentMode: 'demo' } });
    try {
        const registered = await registerAccount({ targetBaseUrl: demo.baseUrl });
        const response = await postCheckout(
            checkoutPayload({ card: '4000000000000000' }),
            registered.body.access_token,
            demo.baseUrl,
        );
        const body = await response.json();
        assert.equal(response.status, 200);
        assert.equal(body.msg, 'Sucesso');
        assert.equal(typeof body.enrollment_id, 'number');

        const enrollment = await demo.app.locals.database.get(
            'SELECT user_id FROM enrollments WHERE id = ?',
            [body.enrollment_id],
        );
        assert.equal(enrollment.user_id, registered.body.user.id);
    } finally {
        await closeApp(demo);
    }
});

test('checkout rejects client-supplied account identity and stores only scrypt password hashes', async () => {
    const registered = await registerAccount();
    const rejected = await postCheckout(
        checkoutPayload({ user_id: 999, email: 'attacker@example.test' }),
        registered.body.access_token,
    );
    assert.equal(rejected.status, 400);

    const response = await postCheckout(checkoutPayload(), registered.body.access_token);
    const body = await response.json();
    assert.equal(response.status, 200);
    assert.equal(body.msg, 'Sucesso');
    assert.equal(typeof body.enrollment_id, 'number');
    assert.equal(JSON.stringify(body).includes('senha-de-teste-123'), false);
    assert.equal(JSON.stringify(body).includes('4111111111111111'), false);

    const user = await app.locals.database.get('SELECT id, pass, role FROM users LIMIT 1');
    assert.match(user.pass, /^scrypt\$/);
    assert.equal(await verifyPassword('senha-de-teste-123', user.pass), true);
    assert.equal(user.role, 'user');
    const enrollment = await app.locals.database.get(
        'SELECT user_id FROM enrollments WHERE id = ?',
        [body.enrollment_id],
    );
    assert.equal(enrollment.user_id, registered.body.user.id);
    const paymentCount = await app.locals.database.get('SELECT COUNT(*) AS count FROM payments');
    assert.equal(paymentCount.count, 1);
});

test('existing accounts require the matching password and duplicate registration is not an account takeover path', async () => {
    const registered = await registerAccount();
    const wrongPassword = await loginAccount({
        email: registered.body.user.email,
        password: 'senha-incorreta-123',
    });
    assert.equal(wrongPassword.response.status, 401);
    assert.deepEqual(wrongPassword.body, { msg: 'Credenciais inválidas' });

    const duplicate = await registerAccount({ email: registered.body.user.email });
    assert.equal(duplicate.response.status, 409);

    const login = await loginAccount({ email: registered.body.user.email });
    assert.equal(login.response.status, 200);
    assert.equal((await postCheckout(checkoutPayload(), login.body.access_token)).status, 200);
});

test('a declined payment creates no enrollment, payment, or audit record', async () => {
    const declined = await startApp({
        paymentProcessor: createFakePaymentProcessor('DENIED'),
    });
    try {
        const registered = await registerAccount({ targetBaseUrl: declined.baseUrl });
        const response = await postCheckout(
            checkoutPayload(),
            registered.body.access_token,
            declined.baseUrl,
        );
        assert.equal(response.status, 400);

        for (const [table, expected] of [
            ['users', 1],
            ['auth_sessions', 1],
            ['enrollments', 0],
            ['payments', 0],
            ['audit_logs', 0],
        ]) {
            const row = await declined.app.locals.database.get(
                `SELECT COUNT(*) AS count FROM ${table}`,
            );
            assert.equal(row.count, expected, `${table} should have ${expected} rows`);
        }
    } finally {
        await closeApp(declined);
    }
});

test('a failure during checkout writes rolls back all checkout data', async () => {
    const db = app.locals.database;
    const registered = await registerAccount();
    const originalRun = db.run.bind(db);
    db.run = (sql, params) => {
        if (sql.startsWith('INSERT INTO payments')) {
            return Promise.reject(new Error('simulated database failure'));
        }
        return originalRun(sql, params);
    };

    const originalConsoleError = console.error;
    const logged = [];
    console.error = (...args) => logged.push(args.join(' '));
    let response;
    try {
        response = await postCheckout(checkoutPayload(), registered.body.access_token);
    } finally {
        db.run = originalRun;
        console.error = originalConsoleError;
    }

    assert.equal(response.status, 500);
    assert.deepEqual(await response.json(), { msg: 'Erro interno' });
    assert.equal(logged.some((line) => line.includes('4111111111111111')), false);
    for (const [table, expected] of [
        ['users', 1],
        ['auth_sessions', 1],
        ['enrollments', 0],
        ['payments', 0],
        ['audit_logs', 0],
    ]) {
        const row = await db.get(`SELECT COUNT(*) AS count FROM ${table}`);
        assert.equal(row.count, expected, `${table} should have ${expected} rows`);
    }
});

test('financial report is paginatable and capped, and authorization follows the current database role', async () => {
    const db = app.locals.database;
    const registered = await registerAccount();
    const token = registered.body.access_token;
    const reportUrl = `${baseUrl}/api/admin/financial-report?limit=1`;
    assert.equal((await fetch(reportUrl, { headers: bearerHeaders(token) })).status, 403);

    await db.withTransaction(async (tx) => {
        await tx.run("UPDATE users SET role = 'admin' WHERE id = ?", [registered.body.user.id]);
        const user = await tx.run(
            'INSERT INTO users (name, email, pass) VALUES (?, ?, ?)',
            ['Relatório', nextEmail('report'), 'not-used-by-report'],
        );
        for (let index = 0; index < 101; index += 1) {
            const enrollment = await tx.run(
                'INSERT INTO enrollments (user_id, course_id) VALUES (?, ?)',
                [user.lastID, 1],
            );
            await tx.run(
                'INSERT INTO payments (enrollment_id, amount, status) VALUES (?, ?, ?)',
                [enrollment.lastID, 10, 'PAID'],
            );
        }
    });

    const response = await fetch(reportUrl, { headers: bearerHeaders(token) });
    const report = await response.json();
    assert.equal(response.status, 200);
    assert.equal(report.length, 1);
    assert.equal(report[0].total_students, 101);
    assert.equal(report[0].revenue, 1010);
    assert.equal(report[0].students.length, 100);
    assert.equal(report[0].students_truncated, true);

    const invalidPage = await fetch(`${baseUrl}/api/admin/financial-report?limit=-1`, {
        headers: bearerHeaders(token),
    });
    assert.equal(invalidPage.status, 400);

    await db.run("UPDATE users SET role = 'user' WHERE id = ?", [registered.body.user.id]);
    assert.equal((await fetch(reportUrl, { headers: bearerHeaders(token) })).status, 403);
});

test('user deletion remains fixed at 410 without persistence access and requires authentication', async () => {
    const controllers = createControllers({});
    let controllerStatus;
    let controllerBody;
    controllers.rejectUserDeletion({}, {
        status(status) {
            controllerStatus = status;
            return this;
        },
        json(body) {
            controllerBody = body;
            return this;
        },
    });
    assert.equal(controllerStatus, 410);
    assert.deepEqual(controllerBody, { msg: 'Operação desativada' });

    const anonymous = await fetch(`${baseUrl}/api/users/1`, { method: 'DELETE' });
    assert.equal(anonymous.status, 401);

    const registered = await registerAccount();
    const response = await fetch(`${baseUrl}/api/users/${registered.body.user.id}`, {
        method: 'DELETE',
        headers: bearerHeaders(registered.body.access_token),
    });
    assert.equal(response.status, 410);
    assert.deepEqual(await response.json(), { msg: 'Operação desativada' });
    assert.equal((await app.locals.database.get('SELECT COUNT(*) AS count FROM users')).count, 1);
});

test('application instances use isolated in-memory databases and protect reports', async () => {
    const second = await startApp();
    try {
        const anonymous = await fetch(`${second.baseUrl}/api/admin/financial-report`);
        assert.equal(anonymous.status, 401);

        const registered = await registerAccount({ targetBaseUrl: second.baseUrl });
        await second.app.locals.database.run(
            "UPDATE users SET role = 'admin' WHERE id = ?",
            [registered.body.user.id],
        );
        const response = await fetch(`${second.baseUrl}/api/admin/financial-report`, {
            headers: bearerHeaders(registered.body.access_token),
        });
        assert.equal(response.status, 200);
        assert.deepEqual(await response.json(), [
            {
                course: 'Introdução à arquitetura de software',
                revenue: 0,
                total_students: 0,
                students: [],
                students_truncated: false,
            },
            {
                course: 'Fundamentos de APIs REST',
                revenue: 0,
                total_students: 0,
                students: [],
                students_truncated: false,
            },
        ]);
    } finally {
        await closeApp(second);
    }
});

test('protected routes authenticate before parsing JSON, then reject malformed JSON as a client error', async () => {
    const anonymousMalformed = await fetch(`${baseUrl}/api/checkout`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: '{',
    });
    assert.equal(anonymousMalformed.status, 401);

    const registered = await registerAccount();
    const response = await fetch(`${baseUrl}/api/checkout`, {
        method: 'POST',
        headers: {
            'content-type': 'application/json',
            ...bearerHeaders(registered.body.access_token),
        },
        body: '{',
    });
    assert.equal(response.status, 400);
    assert.deepEqual(await response.json(), { msg: 'JSON inválido' });
});
