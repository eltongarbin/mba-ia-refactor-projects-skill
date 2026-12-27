const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { after, before, beforeEach, test } = require('node:test');
const { createApp } = require('./app');
const { createConfig } = require('./config');
const { Database } = require('./database');
const { createControllers } = require('./controllers');
const { runEmailOutboxWorker } = require('./email-outbox-worker');
const {
    loadEmailDeliveryAdapter,
    readEmailOutboxWorkerConfig,
    runEmailOutboxWorkerProcess,
    startEmailOutboxWorker,
} = require('./email-outbox-worker-main');
const { migrateMoney } = require('./migrate-money');
const { assertSafeCents, centsToMajor, decimalMajorToCentsHalfUp } = require('./money');
const {
    createEmailOutboxService,
    createSessionMaintenanceService,
    hashPassword,
    verifyPassword,
} = require('./services');

let server;
let app;
let baseUrl;
let emailSequence = 0;
let checkoutSequence = 0;
const TEST_IDEMPOTENCY_SECRET = 'test-only-idempotency-secret-32-bytes-minimum';
const emailDeliveriesByBaseUrl = new Map();
const appsByBaseUrl = new Map();

function createFakeEmailDelivery() {
    return {
        messages: [],
        async sendVerificationEmail(message) {
            this.messages.push(message);
        },
    };
}

async function startApp(options = {}) {
    const emailDelivery = options.emailDelivery || createFakeEmailDelivery();
    const emailOutboxEncryptionKey = options.emailOutboxEncryptionKey
        || crypto.randomBytes(32).toString('base64url');
    const createdApp = await createApp({
        config: {
            databasePath: ':memory:',
            seedDatabase: true,
            environment: 'test',
            authRateLimitMax: 10000,
            paymentIdempotencySecret: TEST_IDEMPOTENCY_SECRET,
            ...options.config,
        },
        emailDelivery,
        emailOutboxEncryptionKey,
        paymentProcessor: options.paymentProcessor,
    });
    const httpServer = createdApp.listen(0);
    await new Promise((resolve, reject) => {
        httpServer.once('listening', resolve);
        httpServer.once('error', reject);
    });
    const address = httpServer.address();
    const instanceBaseUrl = `http://127.0.0.1:${address.port}`;
    emailDeliveriesByBaseUrl.set(instanceBaseUrl, emailDelivery);
    appsByBaseUrl.set(instanceBaseUrl, createdApp);
    return {
        app: createdApp,
        server: httpServer,
        baseUrl: instanceBaseUrl,
        emailDelivery,
        emailOutboxEncryptionKey,
    };
}

function createFakePaymentProcessor(options = {}) {
    const behavior = {
        authorizationStatus: 'AUTHORIZED',
        captureStatus: 'CAPTURED',
        failAuthorize: false,
        failCapture: false,
        ...options,
    };
    const authorizations = new Map();
    const captures = new Map();
    const calls = { authorize: 0, capture: 0 };
    const requests = { authorize: [], capture: [] };

    return {
        enabled: true,
        behavior,
        calls,
        requests,
        async reconcileAuthorization({ idempotencyKey }) {
            return authorizations.get(idempotencyKey) || { status: 'NOT_FOUND' };
        },
        async authorize({ card, amountCents, currency, idempotencyKey }) {
            calls.authorize += 1;
            requests.authorize.push({ amountCents, currency, idempotencyKey });
            if (behavior.failAuthorize) throw new Error('simulated authorization timeout');
            if (!authorizations.has(idempotencyKey)) {
                authorizations.set(idempotencyKey, {
                    status: behavior.authorizationStatus,
                    authorizationId: behavior.authorizationStatus === 'AUTHORIZED'
                        ? `fake-${crypto.createHash('sha256').update(`${idempotencyKey}:${card}`).digest('hex').slice(0, 20)}`
                        : undefined,
                });
            }
            return authorizations.get(idempotencyKey);
        },
        async reconcileCapture({ idempotencyKey }) {
            return captures.get(idempotencyKey) || { status: 'NOT_FOUND' };
        },
        async capture({ amountCents, currency, idempotencyKey }) {
            calls.capture += 1;
            requests.capture.push({ amountCents, currency, idempotencyKey });
            if (behavior.failCapture) throw new Error('simulated capture timeout');
            if (!captures.has(idempotencyKey)) {
                captures.set(idempotencyKey, { status: behavior.captureStatus });
            }
            return captures.get(idempotencyKey);
        },
    };
}

function nextEmail(label = 'cliente') {
    emailSequence += 1;
    return `${label}-${emailSequence}@example.test`;
}

async function submitRegistration({
    targetBaseUrl = baseUrl,
    name = 'Cliente de teste',
    email,
    password = 'senha-de-teste-123',
} = {}) {
    const submittedEmail = email || nextEmail();
    const response = await fetch(`${targetBaseUrl}/api/register`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ name, email: submittedEmail, password }),
    });
    return {
        response,
        body: await response.json(),
        email: submittedEmail.toLowerCase(),
        targetBaseUrl,
        password,
    };
}

async function registerAccount(options = {}) {
    const registration = await submitRegistration(options);
    if (registration.response.status !== 202) return registration;

    const registeredApp = appsByBaseUrl.get(registration.targetBaseUrl);
    if (registeredApp) await registeredApp.locals.emailOutboxService.dispatchPending();
    const delivery = emailDeliveriesByBaseUrl.get(registration.targetBaseUrl);
    const messages = delivery?.messages.filter(
        (message) => message.recipient === registration.email,
    ) || [];
    const verificationMessage = messages.at(-1);
    if (!verificationMessage) return registration;

    const verificationResponse = await fetch(
        `${registration.targetBaseUrl}/api/verify-email`,
        {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ token: verificationMessage.token }),
        },
    );
    const login = await loginAccount({
        targetBaseUrl: registration.targetBaseUrl,
        email: registration.email,
        password: registration.password,
    });
    return {
        ...registration,
        body: login.body,
        registrationBody: registration.body,
        verificationResponse,
        loginResponse: login.response,
    };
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

async function postCheckout(
    payload,
    token,
    targetBaseUrl = baseUrl,
    idempotencyKey,
) {
    const key = idempotencyKey === undefined
        ? `test-checkout-${++checkoutSequence}-key`
        : idempotencyKey;
    return fetch(`${targetBaseUrl}/api/checkout`, {
        method: 'POST',
        headers: {
            'content-type': 'application/json',
            ...(token ? bearerHeaders(token) : {}),
            ...(key === null ? {} : { 'Idempotency-Key': key }),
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
    emailDeliveriesByBaseUrl.delete(instance.baseUrl);
    appsByBaseUrl.delete(instance.baseUrl);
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
        await db.run('DELETE FROM email_verification_tokens');
        await db.run('DELETE FROM email_outbox');
        await db.run('DELETE FROM audit_logs');
        await db.run('DELETE FROM checkout_attempts');
        await db.run('DELETE FROM payments');
        await db.run('DELETE FROM enrollments');
        await db.run('DELETE FROM users');
    });
});

test('payment mode defaults to disabled and validates demo configuration', () => {
    const previousMode = process.env.PAYMENT_MODE;
    delete process.env.PAYMENT_MODE;
    try {
        assert.equal(createConfig().paymentMode, 'disabled');
    } finally {
        if (previousMode === undefined) delete process.env.PAYMENT_MODE;
        else process.env.PAYMENT_MODE = previousMode;
    }

    assert.equal(createConfig({
        paymentMode: 'demo',
        environment: 'test',
        paymentIdempotencySecret: TEST_IDEMPOTENCY_SECRET,
    }).paymentMode, 'demo');
    assert.throws(
        () => createConfig({ paymentMode: 'demo', environment: 'production' }),
        /só é permitido em desenvolvimento ou teste/,
    );
    assert.throws(
        () => createConfig({ paymentMode: 'demo' }),
        /só é permitido em desenvolvimento ou teste/,
    );
    assert.throws(
        () => createConfig({
            paymentMode: 'demo',
            environment: 'test',
            paymentIdempotencySecret: 'short',
        }),
        /pelo menos 32 bytes/,
    );
    assert.throws(() => createConfig({ paymentMode: 'live' }), /PAYMENT_MODE/);
});

test('BRL conversion rounds half up and rejects unsafe or invalid cents', () => {
    for (const [major, cents] of [
        [0, 0],
        [0.004, 0],
        [0.005, 1],
        [1.004, 100],
        [1.005, 101],
        [2.675, 268],
        [12.345, 1235],
        [99.9, 9990],
        [1e3, 100000],
    ]) {
        assert.equal(decimalMajorToCentsHalfUp(major), cents, `${major} BRL`);
    }
    assert.equal(centsToMajor(9990), 99.9);
    assert.equal(assertSafeCents(Number.MAX_SAFE_INTEGER), Number.MAX_SAFE_INTEGER);

    for (const invalid of [-0.01, Number.NaN, Number.POSITIVE_INFINITY, '1.25', null]) {
        assert.throws(() => decimalMajorToCentsHalfUp(invalid));
    }
    for (const invalid of [-1, 1.5, Number.MAX_SAFE_INTEGER + 1, null]) {
        assert.throws(() => assertSafeCents(invalid));
        assert.throws(() => centsToMajor(invalid));
    }
    assert.throws(() => decimalMajorToCentsHalfUp(90071992547409.92), /safe integer cents/);
});

test('health, registration, and login are public; protected routes reject anonymous requests', async () => {
    const health = await fetch(`${baseUrl}/api/health`);
    assert.equal(health.status, 200);
    assert.deepEqual(await health.json(), { status: 'ok' });

    assert.equal((await postCheckout(checkoutPayload())).status, 401);
    assert.equal((await fetch(`${baseUrl}/api/admin/financial-report`)).status, 401);
    assert.equal((await fetch(`${baseUrl}/api/users/1`, { method: 'DELETE' })).status, 401);
    assert.equal((await fetch(`${baseUrl}/api/not-a-public-route`)).status, 401);

    const registered = await submitRegistration();
    assert.equal(registered.response.status, 202);
    assert.deepEqual(registered.body, {
        message: 'Se o endereço puder ser cadastrado, as instruções de verificação serão enviadas.',
    });
    assert.equal('access_token' in registered.body, false);
    await app.locals.emailOutboxService.dispatchPending();

    const blockedLogin = await loginAccount({ email: registered.email });
    assert.equal(blockedLogin.response.status, 401);

    const verificationMessage = emailDeliveriesByBaseUrl.get(baseUrl).messages.at(-1);
    assert.equal(verificationMessage.recipient, registered.email);
    const verification = await fetch(`${baseUrl}/api/verify-email`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ token: verificationMessage.token }),
    });
    assert.equal(verification.status, 200);
    const login = await loginAccount({ email: registered.email });
    assert.equal(login.response.status, 200);
    assert.equal(typeof login.body.access_token, 'string');
    assert.equal(login.body.user.email, registered.email);
    assert.equal('pass' in login.body.user, false);
});

test('registration requires 12 characters while existing 8-to-11-character passwords still log in', async () => {
    const rejected = await registerAccount({ password: 'x'.repeat(11) });
    assert.equal(rejected.response.status, 400);

    const accepted = await registerAccount({ password: 'x'.repeat(12) });
    assert.equal(accepted.response.status, 202);

    for (const passwordLength of [8, 11]) {
        const password = 'p'.repeat(passwordLength);
        const email = nextEmail(`existing-${passwordLength}`);
        const passwordHash = await hashPassword(password);
        await app.locals.database.run(
            'INSERT INTO users (name, email, pass, email_verified_at) VALUES (?, ?, ?, ?)',
            ['Conta existente', email, passwordHash, new Date().toISOString()],
        );

        const login = await loginAccount({ email, password });
        assert.equal(login.response.status, 200);
        assert.equal(login.body.user.email, email);
    }
});

test('public authentication endpoints enforce a per-IP request limit', async () => {
    const limited = await startApp({
        config: { authRateLimitMax: 1, authRateLimitWindowMs: 60000 },
    });
    try {
        const email = nextEmail('limit');
        const first = await submitRegistration({ targetBaseUrl: limited.baseUrl, email });
        assert.equal(first.response.status, 202);

        const blocked = await loginAccount({
            targetBaseUrl: limited.baseUrl,
            email,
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

test('registration rejects role assignment and returns a generic result for duplicate email', async () => {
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

    const registered = await submitRegistration({ email });
    const duplicate = await submitRegistration({ email });
    await app.locals.emailOutboxService.dispatchPending();
    assert.equal(registered.response.status, 202);
    assert.equal(duplicate.response.status, 202);
    assert.deepEqual(duplicate.body, registered.body);
    assert.equal('access_token' in registered.body, false);
    assert.deepEqual(await app.locals.database.get('SELECT COUNT(*) AS count FROM users'), { count: 1 });
    assert.equal(
        emailDeliveriesByBaseUrl.get(baseUrl).messages.filter((message) => message.recipient === email).length,
        1,
    );
});

test('email verification uses a one-time digest token and gates login', async () => {
    const email = nextEmail('verify');
    const registration = await submitRegistration({ email });
    assert.equal(registration.response.status, 202);
    await app.locals.emailOutboxService.dispatchPending();

    const user = await app.locals.database.get(
        'SELECT id, email_verified_at FROM users WHERE email = ?',
        [email],
    );
    assert.equal(user.email_verified_at, null);
    assert.equal((await loginAccount({ email })).response.status, 401);

    const message = emailDeliveriesByBaseUrl.get(baseUrl).messages.at(-1);
    const expectedDigest = crypto.createHash('sha256').update(message.token, 'utf8').digest('hex');
    const storedToken = await app.locals.database.get(
        'SELECT token_digest, expires_at, consumed_at FROM email_verification_tokens WHERE user_id = ?',
        [user.id],
    );
    assert.equal(storedToken.token_digest, expectedDigest);
    assert.notEqual(storedToken.token_digest, message.token);
    assert.ok(storedToken.expires_at > Date.now());
    assert.equal(storedToken.consumed_at, null);

    const verify = async (token) => fetch(`${baseUrl}/api/verify-email`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ token }),
    });
    assert.equal((await verify(message.token)).status, 200);
    assert.ok((await app.locals.database.get(
        'SELECT email_verified_at FROM users WHERE id = ?',
        [user.id],
    )).email_verified_at);
    assert.equal((await verify(message.token)).status, 400);
    assert.equal((await loginAccount({ email })).response.status, 200);

    const expired = await submitRegistration({ email: nextEmail('expired') });
    await app.locals.emailOutboxService.dispatchPending();
    const expiredMessage = emailDeliveriesByBaseUrl.get(baseUrl).messages.at(-1);
    await app.locals.database.run(
        'UPDATE email_verification_tokens SET expires_at = ? WHERE token_digest = ?',
        [Date.now() - 1, crypto.createHash('sha256').update(expiredMessage.token).digest('hex')],
    );
    assert.equal((await verify(expiredMessage.token)).status, 400);
    assert.equal((await loginAccount({ email: expired.email })).response.status, 401);
    assert.equal((await verify(crypto.randomBytes(32).toString('base64url'))).status, 400);
});

test('email outbox encrypts pending messages and retries delivery failures', async () => {
    let shouldFail = true;
    const delivery = {
        messages: [],
        async sendVerificationEmail(message) {
            if (shouldFail) throw new Error('simulated delivery failure');
            this.messages.push(message);
        },
    };
    const pending = await startApp({ emailDelivery: delivery });
    try {
        const registration = await submitRegistration({
            targetBaseUrl: pending.baseUrl,
            email: nextEmail('outbox'),
        });
        assert.equal(registration.response.status, 202);

        const queued = await pending.app.locals.database.get(`
            SELECT payload_iv, payload_tag, payload_ciphertext, attempts, delivered_at
            FROM email_outbox
            WHERE delivered_at IS NULL
            LIMIT 1
        `);
        const messageTokenDigest = await pending.app.locals.database.get(
            'SELECT token_digest FROM email_verification_tokens LIMIT 1',
        );
        assert.equal(queued.attempts, 0);
        assert.equal(delivery.messages.length, 0);
        assert.equal(queued.delivered_at, null);
        assert.ok(queued.payload_ciphertext);
        assert.equal(queued.payload_ciphertext.includes(registration.email), false);
        assert.notEqual(queued.payload_ciphertext, messageTokenDigest.token_digest);

        const failedDispatch = await pending.app.locals.emailOutboxService.dispatchPending(10);
        assert.deepEqual(failedDispatch, { delivered: 0, failed: 1 });
        const afterFailure = await pending.app.locals.database.get(
            'SELECT attempts FROM email_outbox LIMIT 1',
        );
        assert.equal(afterFailure.attempts, 1);

        shouldFail = false;
        const retry = await pending.app.locals.emailOutboxService.dispatchPending(10, Date.now() + 2000);
        assert.deepEqual(retry, { delivered: 1, failed: 0 });
        assert.equal(delivery.messages.length, 1);
        assert.equal(delivery.messages[0].recipient, registration.email);
        assert.equal(delivery.messages[0].verificationEndpoint, '/api/verify-email');
        const delivered = await pending.app.locals.database.get(
            'SELECT payload_iv, payload_tag, payload_ciphertext, delivered_at FROM email_outbox LIMIT 1',
        );
        assert.ok(delivered.delivered_at);
        assert.equal(delivered.payload_ciphertext, null);
    } finally {
        await closeApp(pending);
    }
});

test('outbox leases prevent concurrent claims and reject a stale worker after lease expiry', async () => {
    const encryptionKey = crypto.randomBytes(32).toString('base64url');
    const pending = await startApp({ emailOutboxEncryptionKey: encryptionKey });
    let firstStarted;
    let releaseFirst;
    let deliveryCalls = 0;
    const started = new Promise((resolve) => { firstStarted = resolve; });
    const delivery = {
        messages: [],
        async sendVerificationEmail(message) {
            deliveryCalls += 1;
            if (deliveryCalls === 1) {
                firstStarted();
                await new Promise((resolve) => { releaseFirst = resolve; });
            }
            this.messages.push(message);
        },
    };
    const service = createEmailOutboxService(pending.app.locals.database, {
        emailDelivery: delivery,
        encryptionKey,
        leaseMs: 100,
        retryBaseMs: 10,
        retryMaxMs: 20,
        maxAttempts: 2,
    });

    try {
        const registration = await submitRegistration({
            targetBaseUrl: pending.baseUrl,
            email: nextEmail('lease'),
        });
        assert.equal(registration.response.status, 202);
        const now = Date.now();
        const firstDispatch = service.dispatchPending(10, now);
        await started;

        assert.deepEqual(await service.dispatchPending(10, now), { delivered: 0, failed: 0 });
        assert.equal(deliveryCalls, 1);
        assert.deepEqual(await service.dispatchPending(10, now + 101), {
            delivered: 1,
            failed: 0,
        });
        releaseFirst();
        assert.deepEqual(await firstDispatch, { delivered: 0, failed: 1 });
        assert.equal(deliveryCalls, 2);
        assert.equal(delivery.messages[0].idempotencyKey, delivery.messages[1].idempotencyKey);
        assert.match(delivery.messages[0].idempotencyKey, /^email-outbox-/);
        const row = await pending.app.locals.database.get(
            'SELECT delivered_at, attempts, lease_token FROM email_outbox LIMIT 1',
        );
        assert.ok(row.delivered_at);
        assert.equal(row.attempts, 0);
        assert.equal(row.lease_token, null);
    } finally {
        releaseFirst?.();
        await closeApp(pending);
    }
});

test('outbox retries use bounded backoff and dead-letter after the configured attempts', async () => {
    const encryptionKey = crypto.randomBytes(32).toString('base64url');
    const pending = await startApp({ emailOutboxEncryptionKey: encryptionKey });
    const delivery = {
        keys: [],
        async sendVerificationEmail(message) {
            this.keys.push(message.idempotencyKey);
            throw new Error('simulated delivery failure');
        },
    };
    const service = createEmailOutboxService(pending.app.locals.database, {
        emailDelivery: delivery,
        encryptionKey,
        leaseMs: 100,
        retryBaseMs: 10,
        retryMaxMs: 15,
        maxAttempts: 3,
    });

    try {
        const registration = await submitRegistration({
            targetBaseUrl: pending.baseUrl,
            email: nextEmail('retry'),
        });
        assert.equal(registration.response.status, 202);
        const now = Date.now();
        assert.deepEqual(await service.dispatchPending(10, now), { delivered: 0, failed: 1 });
        const firstFailure = await pending.app.locals.database.get(
            'SELECT attempts, next_attempt_at, dead_lettered_at FROM email_outbox LIMIT 1',
        );
        assert.equal(firstFailure.attempts, 1);
        assert.equal(firstFailure.next_attempt_at, now + 10);
        assert.equal(firstFailure.dead_lettered_at, null);
        assert.deepEqual(await service.dispatchPending(10, now + 9), {
            delivered: 0,
            failed: 0,
        });
        assert.deepEqual(await service.dispatchPending(10, now + 10), {
            delivered: 0,
            failed: 1,
        });
        const secondFailure = await pending.app.locals.database.get(
            'SELECT attempts, next_attempt_at, dead_lettered_at FROM email_outbox LIMIT 1',
        );
        assert.equal(secondFailure.attempts, 2);
        assert.equal(secondFailure.next_attempt_at, now + 25);
        assert.equal(secondFailure.dead_lettered_at, null);
        assert.deepEqual(await service.dispatchPending(10, now + 25), {
            delivered: 0,
            failed: 1,
        });
        const thirdFailure = await pending.app.locals.database.get(
            'SELECT attempts, next_attempt_at, dead_lettered_at FROM email_outbox LIMIT 1',
        );
        assert.equal(thirdFailure.attempts, 3);
        assert.equal(thirdFailure.next_attempt_at, now + 25);
        assert.equal(thirdFailure.dead_lettered_at, now + 25);
        assert.deepEqual(await service.dispatchPending(10, now + 1000), {
            delivered: 0,
            failed: 0,
        });
        assert.equal(delivery.keys.length, 3);
        assert.equal(delivery.keys[0], delivery.keys[1]);
        assert.equal(delivery.keys[1], delivery.keys[2]);
    } finally {
        await closeApp(pending);
    }
});

test('email worker stops on abort and reports dispatch errors to its callback', async () => {
    const controller = new AbortController();
    let dispatches = 0;
    await runEmailOutboxWorker({
        emailOutboxService: {
            async dispatchPending() {
                dispatches += 1;
                controller.abort();
            },
        },
        signal: controller.signal,
        pollIntervalMs: 1,
    });
    assert.equal(dispatches, 1);

    const failingController = new AbortController();
    const reportedErrors = [];
    await runEmailOutboxWorker({
        emailOutboxService: {
            async dispatchPending() {
                throw new Error('synthetic worker failure');
            },
        },
        signal: failingController.signal,
        pollIntervalMs: 1,
        onError(error) {
            reportedErrors.push(error);
            failingController.abort();
        },
    });
    assert.equal(reportedErrors.length, 1);
    assert.match(reportedErrors[0].message, /synthetic worker failure/);
});

test('standalone email worker uses the existing database without seeding', async () => {
    const database = await Database.open(':memory:');
    const originalInitialize = database.initialize.bind(database);
    const initializationOptions = [];
    database.initialize = async (options) => {
        initializationOptions.push(options);
        return originalInitialize(options);
    };
    const encryptionKey = crypto.randomBytes(32).toString('base64url');
    const emailDelivery = createFakeEmailDelivery();
    const controller = new AbortController();
    const batchResults = [];

    try {
        await database.initialize({ seedDatabase: false });
        initializationOptions.length = 0;
        await database.run(
            `INSERT INTO users (name, email, pass, email_verified_at)
             VALUES (?, ?, ?, ?)`,
            ['Worker test', 'worker@example.test', 'synthetic-only', new Date().toISOString()],
        );
        const user = await database.get('SELECT id FROM users WHERE email = ?', [
            'worker@example.test',
        ]);
        const outbox = createEmailOutboxService(database, {
            emailDelivery,
            encryptionKey,
        });
        await outbox.enqueue(database, {
            userId: user.id,
            email: 'worker@example.test',
            token: 'synthetic-verification-token',
        });

        await runEmailOutboxWorkerProcess({
            database,
            emailDelivery,
            encryptionKey,
            signal: controller.signal,
            pollIntervalMs: 1,
            batchSize: 5,
            onResult(result) {
                batchResults.push(result);
                controller.abort();
            },
        });

        assert.deepEqual(initializationOptions, [{ seedDatabase: false }]);
        assert.deepEqual(batchResults, [{ delivered: 1, failed: 0 }]);
        assert.deepEqual(emailDelivery.messages, [{
            recipient: 'worker@example.test',
            token: 'synthetic-verification-token',
            verificationEndpoint: '/api/verify-email',
            idempotencyKey: 'email-outbox-1',
        }]);
        assert.equal((await database.get('SELECT COUNT(*) AS count FROM courses')).count, 0);
        assert.ok((await database.get('SELECT delivered_at FROM email_outbox')).delivered_at);
    } finally {
        await database.close();
    }
});

test('standalone email worker opens a temporary database and loads its adapter module', async (t) => {
    const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'email-outbox-process-'));
    t.after(() => fs.rm(directory, { recursive: true, force: true }));
    const databasePath = path.join(directory, 'worker.sqlite');
    const adapterModulePath = path.join(directory, 'email-adapter.js');
    const encryptionKey = crypto.randomBytes(32).toString('base64url');
    const eventName = `email-outbox-test:${crypto.randomBytes(8).toString('hex')}`;
    const setupDatabase = await Database.open(databasePath);

    try {
        await setupDatabase.initialize({ seedDatabase: false });
        await setupDatabase.run(
            `INSERT INTO users (name, email, pass, email_verified_at)
             VALUES (?, ?, ?, ?)`,
            ['Worker process test', 'worker-process@example.test', 'synthetic-only', new Date().toISOString()],
        );
        const user = await setupDatabase.get(
            'SELECT id FROM users WHERE email = ?',
            ['worker-process@example.test'],
        );
        const outbox = createEmailOutboxService(setupDatabase, {
            emailDelivery: createFakeEmailDelivery(),
            encryptionKey,
        });
        await outbox.enqueue(setupDatabase, {
            userId: user.id,
            email: 'worker-process@example.test',
            token: 'synthetic-process-token',
        });
    } finally {
        await setupDatabase.close();
    }

    await fs.writeFile(adapterModulePath, [
        'module.exports = {',
        '  createEmailDeliveryAdapter() {',
        '    return {',
        '      async sendVerificationEmail(message) {',
        `        process.emit(${JSON.stringify(eventName)}, message);`,
        '      },',
        '    };',
        '  },',
        '};',
    ].join('\n'));

    const controller = new AbortController();
    let deliveredMessage;
    const stopAfterDelivery = (message) => {
        deliveredMessage = message;
        controller.abort();
    };
    process.once(eventName, stopAfterDelivery);
    try {
        await startEmailOutboxWorker({
            env: {
                DATABASE_PATH: databasePath,
                EMAIL_OUTBOX_ENCRYPTION_KEY: encryptionKey,
                EMAIL_DELIVERY_ADAPTER_MODULE: adapterModulePath,
                EMAIL_OUTBOX_POLL_INTERVAL_MS: '1',
                EMAIL_OUTBOX_BATCH_SIZE: '5',
            },
            signal: controller.signal,
        });
    } finally {
        process.removeListener(eventName, stopAfterDelivery);
    }

    assert.deepEqual(deliveredMessage, {
        recipient: 'worker-process@example.test',
        token: 'synthetic-process-token',
        verificationEndpoint: '/api/verify-email',
        idempotencyKey: 'email-outbox-1',
    });
    const verificationDatabase = await Database.open(databasePath);
    try {
        assert.equal((await verificationDatabase.get('SELECT COUNT(*) AS count FROM courses')).count, 0);
        assert.ok((await verificationDatabase.get('SELECT delivered_at FROM email_outbox')).delivered_at);
    } finally {
        await verificationDatabase.close();
    }
});

test('email worker configuration requires a durable database, key, and adapter contract', async (t) => {
    const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'email-outbox-worker-'));
    t.after(() => fs.rm(directory, { recursive: true, force: true }));
    const databasePath = path.join(directory, 'worker.sqlite');
    await fs.writeFile(databasePath, '');

    const encryptionKey = crypto.randomBytes(32).toString('base64url');
    const config = readEmailOutboxWorkerConfig({
        DATABASE_PATH: databasePath,
        EMAIL_OUTBOX_ENCRYPTION_KEY: encryptionKey,
        EMAIL_DELIVERY_ADAPTER_MODULE: './email-adapter.js',
        EMAIL_OUTBOX_POLL_INTERVAL_MS: '2500',
        EMAIL_OUTBOX_BATCH_SIZE: '20',
    }, directory);
    assert.equal(config.databasePath, databasePath);
    assert.equal(config.encryptionKey, encryptionKey);
    assert.equal(config.adapterModulePath, path.join(directory, 'email-adapter.js'));
    assert.equal(config.pollIntervalMs, 2500);
    assert.equal(config.batchSize, 20);
    assert.throws(
        () => readEmailOutboxWorkerConfig({ DATABASE_PATH: ':memory:' }),
        { code: 'WORKER_CONFIG_INVALID' },
    );
    assert.throws(
        () => readEmailOutboxWorkerConfig({
            DATABASE_PATH: databasePath,
            EMAIL_OUTBOX_ENCRYPTION_KEY: 'invalid',
            EMAIL_DELIVERY_ADAPTER_MODULE: './email-adapter.js',
        }, directory),
        { code: 'WORKER_CONFIG_INVALID' },
    );

    const adapter = { async sendVerificationEmail() {} };
    assert.equal(await loadEmailDeliveryAdapter('synthetic-adapter', () => ({
        async createEmailDeliveryAdapter() {
            return adapter;
        },
    })), adapter);
    await assert.rejects(
        loadEmailDeliveryAdapter('synthetic-adapter', () => ({})),
        { code: 'WORKER_CONFIG_INVALID' },
    );
});

test('email registration fails closed when outbox encryption is not configured', async () => {
    const unconfigured = await createApp({
        db: await Database.open(':memory:'),
        config: { environment: 'test', seedDatabase: false },
        emailOutboxEncryptionKey: '',
    });
    let httpServer;
    try {
        httpServer = unconfigured.listen(0);
        await new Promise((resolve, reject) => {
            httpServer.once('listening', resolve);
            httpServer.once('error', reject);
        });
        const address = httpServer.address();
        const response = await fetch(`http://127.0.0.1:${address.port}/api/register`, {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify({
                name: 'Conta não configurada',
                email: nextEmail('unconfigured'),
                password: 'senha-de-teste-123',
            }),
        });
        assert.equal(response.status, 503);
        assert.deepEqual(await response.json(), { msg: 'Verificação de e-mail não configurada' });
        assert.equal((await unconfigured.locals.database.get('SELECT COUNT(*) AS count FROM users')).count, 0);
    } finally {
        if (httpServer) await new Promise((resolve) => httpServer.close(resolve));
        await unconfigured.locals.database.close();
    }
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
            'SELECT role, is_active, email_verified_at FROM users LIMIT 1',
        );
        assert.equal(migratedUser.role, 'user');
        assert.equal(migratedUser.is_active, 1);
        assert.equal(typeof migratedUser.email_verified_at, 'string');
        const sessionsTable = await legacyDb.get(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'auth_sessions'",
        );
        assert.equal(sessionsTable.name, 'auth_sessions');
    } finally {
        await legacyDb.close();
    }
});

test('money migration converts legacy values, preserves rows, and remains idempotent', async () => {
    const legacyDb = await Database.open(':memory:');
    await legacyDb.exec(`
        CREATE TABLE courses (id INTEGER PRIMARY KEY, price REAL NOT NULL);
        CREATE TABLE payments (id INTEGER PRIMARY KEY, amount REAL NOT NULL);
        INSERT INTO courses (id, price) VALUES (7, 1.005), (8, 99.9);
        INSERT INTO payments (id, amount) VALUES (21, 2.675), (22, 0.005);
    `);

    try {
        assert.deepEqual(await migrateMoney(legacyDb), {
            changed: true,
            version: 'money-cents-v1',
        });
        assert.deepEqual(await legacyDb.all(
            'SELECT id, price_cents FROM courses ORDER BY id',
        ), [
            { id: 7, price_cents: 101 },
            { id: 8, price_cents: 9990 },
        ]);
        assert.deepEqual(await legacyDb.all(
            'SELECT id, amount_cents FROM payments ORDER BY id',
        ), [
            { id: 21, amount_cents: 268 },
            { id: 22, amount_cents: 1 },
        ]);
        assert.deepEqual(await migrateMoney(legacyDb), {
            changed: false,
            version: 'money-cents-v1',
        });
    } finally {
        await legacyDb.close();
    }
});

test('money migration rejects invalid existing cents and rolls back unrepresentable legacy values', async () => {
    const partialDb = await Database.open(':memory:');
    await partialDb.exec(`
        CREATE TABLE courses (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL UNIQUE,
            price REAL NOT NULL, price_cents INTEGER,
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE payments (
            id INTEGER PRIMARY KEY, enrollment_id INTEGER,
            amount REAL NOT NULL, amount_cents INTEGER,
            status TEXT NOT NULL, created_at TEXT
        );
        INSERT INTO courses (id, title, price, price_cents) VALUES (1, 'Incomplete cents', 1.0, NULL);
        INSERT INTO payments (id, amount, amount_cents, status) VALUES (1, 1.0, 100, 'PAID');
    `);
    try {
        await assert.rejects(migrateMoney(partialDb), /Invalid BRL cents/);
        const migrationTable = await partialDb.get(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'",
        );
        assert.equal(migrationTable, undefined);
        await assert.rejects(
            partialDb.initialize({ seedDatabase: false }),
            (error) => error.code === 'MONEY_DATA_INVALID',
        );
    } finally {
        await partialDb.close();
    }

    const invalidLegacyDb = await Database.open(':memory:');
    await invalidLegacyDb.exec(`
        CREATE TABLE courses (id INTEGER PRIMARY KEY, price REAL NOT NULL);
        CREATE TABLE payments (id INTEGER PRIMARY KEY, amount REAL NOT NULL);
        INSERT INTO courses (id, price) VALUES (1, 90071992547410);
        INSERT INTO payments (id, amount) VALUES (1, 1.0);
    `);
    try {
        await assert.rejects(migrateMoney(invalidLegacyDb), /safe integer cents/);
        const courseColumns = await invalidLegacyDb.all('PRAGMA table_info(courses)');
        const paymentColumns = await invalidLegacyDb.all('PRAGMA table_info(payments)');
        assert.equal(courseColumns.some((column) => column.name === 'price_cents'), false);
        assert.equal(paymentColumns.some((column) => column.name === 'amount_cents'), false);
    } finally {
        await invalidLegacyDb.close();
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

test('session cleanup applies 30-day terminal retention in bounded batches', async () => {
    const registered = await registerAccount();
    const db = app.locals.database;
    const now = Date.now();
    const retentionMs = 30 * 24 * 60 * 60 * 1000;
    const userId = registered.body.user.id;
    const digests = Object.fromEntries([
        'expired-older-than-retention',
        'revoked-older-than-retention',
        'expired-at-retention-boundary',
        'revoked-within-retention',
        'expired-recently',
        'still-active',
    ].map((label) => [label, crypto.createHash('sha256').update(label).digest('hex')]));

    await db.withTransaction(async (tx) => {
        await tx.run(
            'INSERT INTO auth_sessions (token_digest, user_id, expires_at) VALUES (?, ?, ?)',
            [digests['expired-older-than-retention'], userId, now - retentionMs - 1],
        );
        await tx.run(`
            INSERT INTO auth_sessions (token_digest, user_id, expires_at, revoked_at)
            VALUES (?, ?, ?, ?)
        `, [digests['revoked-older-than-retention'], userId, now + 1000, now - retentionMs - 1]);
        await tx.run(
            'INSERT INTO auth_sessions (token_digest, user_id, expires_at) VALUES (?, ?, ?)',
            [digests['expired-at-retention-boundary'], userId, now - retentionMs],
        );
        await tx.run(`
            INSERT INTO auth_sessions (token_digest, user_id, expires_at, revoked_at)
            VALUES (?, ?, ?, ?)
        `, [digests['revoked-within-retention'], userId, now - retentionMs - 1, now - retentionMs + 1]);
        await tx.run(
            'INSERT INTO auth_sessions (token_digest, user_id, expires_at) VALUES (?, ?, ?)',
            [digests['expired-recently'], userId, now - 1],
        );
        await tx.run(
            'INSERT INTO auth_sessions (token_digest, user_id, expires_at) VALUES (?, ?, ?)',
            [digests['still-active'], userId, now + retentionMs],
        );
        await tx.run(
            'INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)',
            [userId, 'session_cleanup_test', 'keep audit history'],
        );
    });

    const maintenance = createSessionMaintenanceService(db, { retentionMs, batchSize: 1 });
    assert.deepEqual(await maintenance.purgeOldSessions(now), {
        deleted: 1,
        cutoff: now - retentionMs,
    });
    assert.deepEqual(await maintenance.purgeOldSessions(now), {
        deleted: 1,
        cutoff: now - retentionMs,
    });
    assert.equal((await maintenance.purgeOldSessions(now)).deleted, 0);

    const remaining = await db.all('SELECT token_digest FROM auth_sessions');
    const remainingDigests = new Set(remaining.map((row) => row.token_digest));
    for (const label of [
        'expired-at-retention-boundary',
        'revoked-within-retention',
        'expired-recently',
        'still-active',
    ]) {
        assert.equal(remainingDigests.has(digests[label]), true, `${label} should be retained`);
    }
    assert.equal(
        (await db.get("SELECT COUNT(*) AS count FROM audit_logs WHERE action = 'session_cleanup_test'")).count,
        1,
    );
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
        assert.equal(registered.response.status, 202);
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

test('checkout requires an idempotency key and binds it to the exact request', async () => {
    const registered = await registerAccount();
    const withoutKey = await postCheckout(
        checkoutPayload(),
        registered.body.access_token,
        baseUrl,
        null,
    );
    assert.equal(withoutKey.status, 400);

    const key = 'checkout-idempotency-replay-001';
    const first = await postCheckout(
        checkoutPayload(),
        registered.body.access_token,
        baseUrl,
        key,
    );
    const firstBody = await first.json();
    const replay = await postCheckout(
        checkoutPayload(),
        registered.body.access_token,
        baseUrl,
        key,
    );
    assert.equal(first.status, 200);
    assert.equal(replay.status, 200);
    assert.deepEqual(await replay.json(), firstBody);

    const changedRequest = await postCheckout(
        checkoutPayload({ course_id: 2 }),
        registered.body.access_token,
        baseUrl,
        key,
    );
    assert.equal(changedRequest.status, 409);
    assert.deepEqual(await app.locals.database.get(
        'SELECT COUNT(*) AS count FROM checkout_attempts',
    ), { count: 1 });
    assert.deepEqual(await app.locals.database.get(
        'SELECT COUNT(*) AS count FROM enrollments',
    ), { count: 1 });

    const attempt = await app.locals.database.get('SELECT * FROM checkout_attempts LIMIT 1');
    assert.equal(JSON.stringify(attempt).includes('4111111111111111'), false);
    assert.equal(attempt.idempotency_key_digest.includes(key), false);
    assert.equal(attempt.request_fingerprint.includes('4111111111111111'), false);
});

test('checkout uses BRL cents and a replay does not repeat authorization or capture', async () => {
    const processor = createFakePaymentProcessor();
    const isolated = await startApp({ paymentProcessor: processor });
    try {
        const registered = await registerAccount({ targetBaseUrl: isolated.baseUrl });
        const key = 'checkout-cents-replay-001';
        const first = await postCheckout(
            checkoutPayload(),
            registered.body.access_token,
            isolated.baseUrl,
            key,
        );
        assert.equal(first.status, 200);
        const firstBody = await first.json();
        const replay = await postCheckout(
            checkoutPayload(),
            registered.body.access_token,
            isolated.baseUrl,
            key,
        );
        assert.equal(replay.status, 200);
        assert.deepEqual(await replay.json(), firstBody);

        assert.deepEqual(processor.calls, { authorize: 1, capture: 1 });
        for (const operation of ['authorize', 'capture']) {
            assert.equal(processor.requests[operation].length, 1);
            assert.equal(processor.requests[operation][0].amountCents, 9990);
            assert.equal(processor.requests[operation][0].currency, 'BRL');
        }
        const payment = await isolated.app.locals.database.get(
            'SELECT amount, amount_cents FROM payments LIMIT 1',
        );
        assert.deepEqual(payment, { amount: 99.9, amount_cents: 9990 });
    } finally {
        await closeApp(isolated);
    }
});

test('uncertain authorization is queryable only by its owner and resumes on the same key', async () => {
    const processor = createFakePaymentProcessor({ failAuthorize: true });
    const uncertain = await startApp({ paymentProcessor: processor });
    try {
        const owner = await registerAccount({ targetBaseUrl: uncertain.baseUrl });
        const other = await registerAccount({ targetBaseUrl: uncertain.baseUrl });
        const key = 'checkout-authorization-timeout-001';
        const response = await postCheckout(
            checkoutPayload(),
            owner.body.access_token,
            uncertain.baseUrl,
            key,
        );
        assert.equal(response.status, 202);
        const pending = await response.json();
        assert.equal(pending.state, 'AUTHORIZATION_UNKNOWN');
        assert.equal(response.headers.get('location'), `/api/checkout/attempts/${pending.attempt_id}`);

        const statusUrl = `${uncertain.baseUrl}/api/checkout/attempts/${pending.attempt_id}`;
        const ownerStatus = await fetch(statusUrl, {
            headers: bearerHeaders(owner.body.access_token),
        });
        assert.equal(ownerStatus.status, 200);
        assert.deepEqual(await ownerStatus.json(), {
            attempt_id: pending.attempt_id,
            state: 'AUTHORIZATION_UNKNOWN',
            amount: 99.9,
            currency: 'BRL',
            enrollment_id: null,
        });
        assert.equal((await fetch(statusUrl, {
            headers: bearerHeaders(other.body.access_token),
        })).status, 404);
        assert.equal((await uncertain.app.locals.database.get(
            'SELECT COUNT(*) AS count FROM enrollments',
        )).count, 0);

        processor.behavior.failAuthorize = false;
        const resumed = await postCheckout(
            checkoutPayload(),
            owner.body.access_token,
            uncertain.baseUrl,
            key,
        );
        assert.equal(resumed.status, 200);
        assert.equal((await uncertain.app.locals.database.get(
            'SELECT COUNT(*) AS count FROM enrollments',
        )).count, 1);
    } finally {
        await closeApp(uncertain);
    }
});

test('uncertain capture remains without enrollment until reconciliation confirms it', async () => {
    const processor = createFakePaymentProcessor({ failCapture: true });
    const uncertain = await startApp({ paymentProcessor: processor });
    try {
        const registered = await registerAccount({ targetBaseUrl: uncertain.baseUrl });
        const key = 'checkout-capture-timeout-001';
        const first = await postCheckout(
            checkoutPayload(),
            registered.body.access_token,
            uncertain.baseUrl,
            key,
        );
        assert.equal(first.status, 202);
        assert.equal((await first.json()).state, 'CAPTURE_UNKNOWN');
        assert.equal((await uncertain.app.locals.database.get(
            'SELECT COUNT(*) AS count FROM enrollments',
        )).count, 0);
        assert.equal((await uncertain.app.locals.database.get(
            'SELECT COUNT(*) AS count FROM payments',
        )).count, 0);

        processor.behavior.failCapture = false;
        const resumed = await postCheckout(
            checkoutPayload(),
            registered.body.access_token,
            uncertain.baseUrl,
            key,
        );
        assert.equal(resumed.status, 200);
        assert.equal((await uncertain.app.locals.database.get(
            'SELECT COUNT(*) AS count FROM enrollments',
        )).count, 1);
        assert.equal((await uncertain.app.locals.database.get(
            'SELECT COUNT(*) AS count FROM payments',
        )).count, 1);
    } finally {
        await closeApp(uncertain);
    }
});

test('existing accounts require the matching password and duplicate registration is not an account takeover path', async () => {
    const registered = await registerAccount();
    const wrongPassword = await loginAccount({
        email: registered.body.user.email,
        password: 'senha-incorreta-123',
    });
    assert.equal(wrongPassword.response.status, 401);
    assert.deepEqual(wrongPassword.body, { msg: 'Credenciais inválidas' });

    const duplicate = await submitRegistration({ email: registered.body.user.email });
    assert.equal(duplicate.response.status, 202);
    assert.deepEqual(duplicate.body, {
        message: 'Se o endereço puder ser cadastrado, as instruções de verificação serão enviadas.',
    });

    const login = await loginAccount({ email: registered.body.user.email });
    assert.equal(login.response.status, 200);
    assert.equal((await postCheckout(checkoutPayload(), login.body.access_token)).status, 200);
});

test('a declined payment creates no enrollment, payment, or audit record', async () => {
    const declined = await startApp({
        paymentProcessor: createFakePaymentProcessor({ authorizationStatus: 'DECLINED' }),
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

test('a local finalization failure after capture stays pending and safely resumes', async () => {
    const db = app.locals.database;
    const registered = await registerAccount();
    const idempotencyKey = 'checkout-local-finalization-001';
    const originalRun = db.run.bind(db);
    db.run = (sql, params) => {
        if (sql.startsWith('INSERT INTO payments')) {
            return Promise.reject(new Error('simulated database failure'));
        }
        return originalRun(sql, params);
    };

    let response;
    try {
        response = await postCheckout(
            checkoutPayload(),
            registered.body.access_token,
            baseUrl,
            idempotencyKey,
        );
    } finally {
        db.run = originalRun;
    }

    assert.equal(response.status, 202);
    const pending = await response.json();
    assert.equal(pending.state, 'CAPTURE_PENDING');
    assert.equal((await db.get('SELECT COUNT(*) AS count FROM enrollments')).count, 0);
    assert.equal((await db.get('SELECT COUNT(*) AS count FROM payments')).count, 0);
    assert.equal((await db.get('SELECT COUNT(*) AS count FROM audit_logs')).count, 0);

    const resumed = await postCheckout(
        checkoutPayload(),
        registered.body.access_token,
        baseUrl,
        idempotencyKey,
    );
    assert.equal(resumed.status, 200);
    assert.equal((await db.get('SELECT COUNT(*) AS count FROM enrollments')).count, 1);
    assert.equal((await db.get('SELECT COUNT(*) AS count FROM payments')).count, 1);
});

test('financial report is paginatable and capped, and authorization follows the current database role', async () => {
    const db = app.locals.database;
    const registered = await registerAccount();
    const token = registered.body.access_token;
    const reportUrl = `${baseUrl}/api/admin/financial-report?limit=1`;
    assert.equal((await fetch(reportUrl, { headers: bearerHeaders(token) })).status, 403);

    await db.withTransaction(async (tx) => {
        await tx.run("UPDATE users SET role = 'admin' WHERE id = ?", [registered.body.user.id]);
        for (let index = 0; index < 101; index += 1) {
            const user = await tx.run(
                'INSERT INTO users (name, email, pass) VALUES (?, ?, ?)',
                [`Relatório ${index}`, nextEmail('report'), 'not-used-by-report'],
            );
            const enrollment = await tx.run(
                'INSERT INTO enrollments (user_id, course_id) VALUES (?, ?)',
                [user.lastID, 1],
            );
            await tx.run(
                'INSERT INTO payments (enrollment_id, amount, amount_cents, status) VALUES (?, ?, ?, ?)',
                [enrollment.lastID, 10, 1000, 'PAID'],

            );
        }
        for (let index = 0; index < 3; index += 1) {
            const user = await tx.run(
                'INSERT INTO users (name, email, pass) VALUES (?, ?, ?)',
                [`Página 2 - ${index}`, nextEmail('report-page-2'), 'not-used-by-report'],
            );
            const enrollment = await tx.run(
                'INSERT INTO enrollments (user_id, course_id) VALUES (?, ?)',
                [user.lastID, 2],
            );
            await tx.run(
                'INSERT INTO payments (enrollment_id, amount, amount_cents, status) VALUES (?, ?, ?, ?)',
                [
                    enrollment.lastID,
                    index + 1,
                    (index + 1) * 100,
                    index === 1 ? 'DENIED' : 'PAID',
                ],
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
    assert.equal(report[0].students[0].student, 'Relatório 100');
    assert.equal(report[0].students[99].student, 'Relatório 1');
    assert.equal(report[0].students_truncated, true);

    const secondPageResponse = await fetch(
        `${baseUrl}/api/admin/financial-report?limit=1&offset=1`,
        { headers: bearerHeaders(token) },
    );
    const secondPage = await secondPageResponse.json();
    assert.equal(secondPageResponse.status, 200);
    assert.equal(secondPage.length, 1);
    assert.equal(secondPage[0].course, 'Fundamentos de APIs REST');
    assert.equal(secondPage[0].total_students, 3);
    assert.equal(secondPage[0].revenue, 4);
    assert.deepEqual(secondPage[0].students.map((student) => student.student), [
        'Página 2 - 2',
        'Página 2 - 1',
        'Página 2 - 0',
    ]);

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
