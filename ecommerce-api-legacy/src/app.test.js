const assert = require('node:assert/strict');
const { after, before, beforeEach, test } = require('node:test');
const { createApp } = require('./app');
const { createConfig } = require('./config');

let server;
let app;
let baseUrl;

async function startApp(options = {}) {
    const createdApp = await createApp({
        config: { databasePath: ':memory:', seedDatabase: true, ...options.config },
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

async function postCheckout(payload, targetBaseUrl = baseUrl) {
    return fetch(`${targetBaseUrl}/api/checkout`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload),
    });
}

function createFakePaymentProcessor(status = 'PAID') {
    return {
        async charge({ amount }) {
            return { status, amount };
        },
    };
}

function checkoutPayload(overrides = {}) {
    return {
        usr: 'Cliente de teste',
        eml: 'cliente@example.test',
        pwd: 'senha-de-teste-123',
        c_id: 1,
        card: '0000000000000000',
        ...overrides,
    };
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

    assert.equal(createConfig({ paymentMode: 'demo' }).paymentMode, 'demo');
    assert.throws(() => createConfig({ paymentMode: 'live' }), /PAYMENT_MODE/);
});

test('checkout fails closed when payment processing is not configured', async () => {
    const disabled = await startApp({ config: { paymentMode: 'disabled' } });
    try {
        assert.equal(disabled.app.locals.config.paymentMode, 'disabled');
        const response = await postCheckout(checkoutPayload(), disabled.baseUrl);
        assert.equal(response.status, 503);
        assert.deepEqual(await response.json(), {
            msg: 'Processamento de pagamento não configurado',
        });

        for (const table of ['users', 'enrollments', 'payments', 'audit_logs']) {
            const row = await disabled.app.locals.database.get(
                `SELECT COUNT(*) AS count FROM ${table}`,
            );
            assert.equal(row.count, 0, `${table} should remain empty`);
        }
    } finally {
        await new Promise((resolve) => disabled.server.close(resolve));
        await disabled.app.locals.database.close();
    }
});

test('demo payment processing requires explicit demo mode', async () => {
    const demo = await startApp({ config: { paymentMode: 'demo' } });
    try {
        const response = await postCheckout(checkoutPayload({
            eml: 'demo@example.test',
            card: '4000000000000000',
        }), demo.baseUrl);
        const body = await response.json();
        assert.equal(response.status, 200);
        assert.equal(body.msg, 'Sucesso');
    } finally {
        await new Promise((resolve) => demo.server.close(resolve));
        await demo.app.locals.database.close();
    }
});

test('checkout preserves the success payload and stores a password hash', async () => {
    const response = await postCheckout(checkoutPayload());
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.msg, 'Sucesso');
    assert.equal(typeof body.enrollment_id, 'number');
    assert.equal(JSON.stringify(body).includes('senha-de-teste-123'), false);
    assert.equal(JSON.stringify(body).includes('0000000000000000'), false);

    const user = await app.locals.database.get('SELECT pass FROM users LIMIT 1');
    assert.match(user.pass, /^scrypt\$/);
    const paymentCount = await app.locals.database.get('SELECT COUNT(*) AS count FROM payments');
    assert.equal(paymentCount.count, 1);
});

test('existing accounts require the matching password', async () => {
    assert.equal((await postCheckout(checkoutPayload())).status, 200);

    const response = await postCheckout(checkoutPayload({ pwd: 'senha-incorreta-123' }));
    assert.equal(response.status, 401);
    assert.deepEqual(await response.json(), { msg: 'Credenciais inválidas' });

    const enrollmentCount = await app.locals.database.get('SELECT COUNT(*) AS count FROM enrollments');
    assert.equal(enrollmentCount.count, 1);
});

test('a declined payment creates no user, enrollment, payment, or audit record', async () => {
    const declined = await startApp({
        paymentProcessor: createFakePaymentProcessor('DENIED'),
    });
    try {
        const response = await postCheckout(checkoutPayload({
            eml: 'recusado@example.test',
        }), declined.baseUrl);
        assert.equal(response.status, 400);

        for (const table of ['users', 'enrollments', 'payments', 'audit_logs']) {
            const row = await declined.app.locals.database.get(
                `SELECT COUNT(*) AS count FROM ${table}`,
            );
            assert.equal(row.count, 0, `${table} should remain empty`);
        }
    } finally {
        await new Promise((resolve) => declined.server.close(resolve));
        await declined.app.locals.database.close();
    }
});

test('a failure during checkout writes rolls back all checkout data', async () => {
    const db = app.locals.database;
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
        response = await postCheckout(checkoutPayload({ eml: 'rollback@example.test' }));
    } finally {
        db.run = originalRun;
        console.error = originalConsoleError;
    }

    assert.equal(response.status, 500);
    assert.deepEqual(await response.json(), { msg: 'Erro interno' });
    assert.equal(logged.some((line) => line.includes('0000000000000000')), false);
    for (const table of ['users', 'enrollments', 'payments', 'audit_logs']) {
        const row = await db.get(`SELECT COUNT(*) AS count FROM ${table}`);
        assert.equal(row.count, 0, `${table} should be rolled back`);
    }
});

test('financial report is batched, paginatable, and caps students per course', async () => {
    const db = app.locals.database;
    await db.withTransaction(async (tx) => {
        const user = await tx.run(
            'INSERT INTO users (name, email, pass) VALUES (?, ?, ?)',
            ['Relatório', 'report@example.test', 'not-used-by-report'],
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

    const response = await fetch(`${baseUrl}/api/admin/financial-report?limit=1`);
    const report = await response.json();
    assert.equal(response.status, 200);
    assert.equal(report.length, 1);
    assert.equal(report[0].total_students, 101);
    assert.equal(report[0].revenue, 1010);
    assert.equal(report[0].students.length, 100);
    assert.equal(report[0].students_truncated, true);

    const invalidPage = await fetch(`${baseUrl}/api/admin/financial-report?limit=-1`);
    assert.equal(invalidPage.status, 400);
});

test('user deletion is rejected before touching persistence', async () => {
    const db = app.locals.database;
    const originalMethods = { get: db.get, all: db.all, run: db.run };
    db.get = db.all = db.run = () => {
        throw new Error('persistence must not be accessed');
    };
    let response;
    try {
        response = await fetch(`${baseUrl}/api/users/1`, { method: 'DELETE' });
    } finally {
        Object.assign(db, originalMethods);
    }

    assert.equal(response.status, 410);
    assert.deepEqual(await response.json(), { msg: 'Operação desativada' });
});

test('application instances use isolated in-memory databases', async () => {
    const second = await startApp();
    try {
        const response = await fetch(`${second.baseUrl}/api/admin/financial-report`);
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
        await new Promise((resolve) => second.server.close(resolve));
        await second.app.locals.database.close();
    }
});

test('malformed JSON is rejected as a client error', async () => {
    const response = await fetch(`${baseUrl}/api/checkout`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: '{',
    });
    assert.equal(response.status, 400);
    assert.deepEqual(await response.json(), { msg: 'JSON inválido' });
});
