const crypto = require('node:crypto');
const { promisify } = require('node:util');
const repositories = require('./repositories');
const { assertSafeCents, centsToMajor } = require('./money');

const scrypt = promisify(crypto.scrypt);
const AUTH_TOKEN_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const NEW_PASSWORD_MIN_LENGTH = 12;
const PASSWORD_MAX_LENGTH = 256;
const MAX_CONCURRENT_SCRYPT_OPERATIONS = 4;
let activeScryptOperations = 0;

class AppError extends Error {
    constructor(status, message) {
        super(message);
        this.name = 'AppError';
        this.status = status;
    }
}

async function deriveScrypt(password, salt, keyLength) {
    if (activeScryptOperations >= MAX_CONCURRENT_SCRYPT_OPERATIONS) {
        throw new AppError(429, 'Muitas tentativas. Tente novamente mais tarde');
    }

    activeScryptOperations += 1;
    try {
        return await scrypt(password, salt, keyLength);
    } finally {
        activeScryptOperations -= 1;
    }
}

async function hashPassword(password) {
    const salt = crypto.randomBytes(16).toString('hex');
    const digest = (await deriveScrypt(password, salt, 64)).toString('hex');
    return `scrypt$${salt}$${digest}`;
}

async function verifyPassword(password, storedValue) {
    if (typeof password !== 'string' || typeof storedValue !== 'string') return false;
    const [algorithm, salt, storedDigest] = storedValue.split('$');
    if (algorithm !== 'scrypt' || !/^[0-9a-f]{32}$/i.test(salt || '')
        || !/^[0-9a-f]{128}$/i.test(storedDigest || '')) {
        return false;
    }

    try {
        const expected = Buffer.from(storedDigest, 'hex');
        const actual = await deriveScrypt(password, salt, expected.length);
        return crypto.timingSafeEqual(expected, actual);
    } catch (error) {
        if (error instanceof AppError) throw error;
        return false;
    }
}

function digestBearerToken(token) {
    return crypto.createHash('sha256').update(token, 'utf8').digest('hex');
}

function isObject(input) {
    return input !== null && typeof input === 'object' && !Array.isArray(input);
}

function hasOnlyKeys(input, allowedKeys) {
    return isObject(input) && Object.keys(input).every((key) => allowedKeys.has(key));
}

function validateAccountFields(input, { registration }) {
    const allowedKeys = registration
        ? new Set(['name', 'email', 'password'])
        : new Set(['email', 'password']);
    if (!hasOnlyKeys(input, allowedKeys)) {
        throw new AppError(400, 'Dados inválidos');
    }

    const name = registration && typeof input.name === 'string' ? input.name.trim() : '';
    const email = typeof input.email === 'string' ? input.email.trim().toLowerCase() : '';
    const password = typeof input.password === 'string' ? input.password : '';
    if ((registration && (!name || name.length > 120))
        || !/^\S+@\S+\.\S+$/.test(email) || email.length > 254
        || password.length === 0
        || (registration && password.length < NEW_PASSWORD_MIN_LENGTH)
        || password.length > PASSWORD_MAX_LENGTH) {
        throw new AppError(400, 'Dados inválidos');
    }

    return registration ? { name, email, password } : { email, password };
}

function validateCheckout(input) {
    const allowedKeys = new Set(['course_id', 'c_id', 'card']);
    if (!hasOnlyKeys(input, allowedKeys)
        || (input.course_id !== undefined && input.c_id !== undefined)) {
        throw new AppError(400, 'Dados inválidos para finalizar a compra');
    }

    const courseId = Number(input.course_id ?? input.c_id);
    const card = typeof input.card === 'string' ? input.card.trim() : '';
    if (!Number.isSafeInteger(courseId) || courseId <= 0 || !/^\d{12,19}$/.test(card)) {
        throw new AppError(400, 'Dados inválidos para finalizar a compra');
    }

    return { courseId, card };
}

function validateIdempotencyKey(value) {
    if (typeof value !== 'string' || !/^[A-Za-z0-9._~-]{16,128}$/.test(value)) {
        throw new AppError(400, 'Cabeçalho Idempotency-Key obrigatório ou inválido');
    }
    return value;
}

const EMAIL_VERIFICATION_TOKEN_TTL_MS = 24 * 60 * 60 * 1000;
const SESSION_RETENTION_MS = 30 * 24 * 60 * 60 * 1000;
const DEFAULT_OUTBOX_BATCH_SIZE = 50;
const MAX_OUTBOX_BATCH_SIZE = 100;
const DEFAULT_OUTBOX_LEASE_MS = 60 * 1000;
const DEFAULT_OUTBOX_RETRY_BASE_MS = 1000;
const DEFAULT_OUTBOX_RETRY_MAX_MS = 60 * 60 * 1000;
const DEFAULT_OUTBOX_MAX_ATTEMPTS = 8;
const DEFAULT_SESSION_PURGE_BATCH_SIZE = 500;
const MAX_SESSION_PURGE_BATCH_SIZE = 1000;

function decodeOutboxEncryptionKey(value) {
    if (typeof value !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(value)) return null;
    const key = Buffer.from(value, 'base64url');
    return key.length === 32 ? key : null;
}

function encryptOutboxPayload(key, payload) {
    const iv = crypto.randomBytes(12);
    const cipher = crypto.createCipheriv('aes-256-gcm', key, iv);
    const ciphertext = Buffer.concat([
        cipher.update(JSON.stringify(payload), 'utf8'),
        cipher.final(),
    ]);
    return {
        iv: iv.toString('base64url'),
        tag: cipher.getAuthTag().toString('base64url'),
        ciphertext: ciphertext.toString('base64url'),
    };
}

function decryptOutboxPayload(key, encryptedPayload) {
    const decipher = crypto.createDecipheriv(
        'aes-256-gcm',
        key,
        Buffer.from(encryptedPayload.payload_iv, 'base64url'),
    );
    decipher.setAuthTag(Buffer.from(encryptedPayload.payload_tag, 'base64url'));
    const plaintext = Buffer.concat([
        decipher.update(Buffer.from(encryptedPayload.payload_ciphertext, 'base64url')),
        decipher.final(),
    ]).toString('utf8');
    return JSON.parse(plaintext);
}

function createEmailOutboxService(db, {
    emailDelivery,
    encryptionKey,
    leaseMs = DEFAULT_OUTBOX_LEASE_MS,
    retryBaseMs = DEFAULT_OUTBOX_RETRY_BASE_MS,
    retryMaxMs = DEFAULT_OUTBOX_RETRY_MAX_MS,
    maxAttempts = DEFAULT_OUTBOX_MAX_ATTEMPTS,
} = {}) {
    const key = decodeOutboxEncryptionKey(encryptionKey);
    const delivery = emailDelivery || {
        async sendVerificationEmail() {
            throw new Error('No email delivery adapter is configured');
        },
    };
    if (![leaseMs, retryBaseMs, retryMaxMs, maxAttempts].every(Number.isSafeInteger)
        || leaseMs < 1 || retryBaseMs < 1 || retryMaxMs < retryBaseMs
        || maxAttempts < 1 || maxAttempts > 100) {
        throw new TypeError('Invalid email outbox retry configuration');
    }

    function ensureReady() {
        if (!key) {
            throw new AppError(503, 'Verificação de e-mail não configurada');
        }
    }

    return {
        ensureReady,

        async enqueue(database, { userId, email, token }) {
            ensureReady();
            const encryptedPayload = encryptOutboxPayload(key, { email, token });
            return repositories.createEmailOutboxMessage(database, userId, encryptedPayload);
        },

        async dispatchPending(limit = DEFAULT_OUTBOX_BATCH_SIZE, now = Date.now()) {
            if (!Number.isSafeInteger(limit) || limit < 1 || limit > MAX_OUTBOX_BATCH_SIZE
                || !Number.isSafeInteger(now) || now < 0) {
                throw new AppError(400, 'Limite ou horário de envio inválido');
            }
            ensureReady();
            const claimed = await repositories.claimPendingEmailOutboxMessages(db, {
                limit,
                now,
                leaseMs,
                maxAttempts,
            });
            let delivered = 0;
            let failed = 0;

            for (const message of claimed) {
                try {
                    const payload = decryptOutboxPayload(key, message);
                    await delivery.sendVerificationEmail({
                        recipient: payload.email,
                        token: payload.token,
                        verificationEndpoint: '/api/verify-email',
                        idempotencyKey: `email-outbox-${message.id}`,
                    });
                    const marked = await repositories.markEmailOutboxMessageDelivered(
                        db,
                        message.id,
                        message.lease_token,
                        now,
                    );
                    if (marked) delivered += 1;
                    else failed += 1;
                } catch (_error) {
                    const retryDelay = Math.min(
                        retryMaxMs,
                        retryBaseMs * (2 ** Math.min(message.attempts, 30)),
                    );
                    await repositories.recordEmailOutboxFailure(
                        db,
                        message.id,
                        message.lease_token,
                        {
                            now,
                            nextAttemptAt: now + retryDelay,
                            maxAttempts,
                        },
                    );
                    failed += 1;
                }
            }

            return { delivered, failed };
        },
    };
}

function createSessionMaintenanceService(db, {
    retentionMs = SESSION_RETENTION_MS,
    batchSize = DEFAULT_SESSION_PURGE_BATCH_SIZE,
} = {}) {
    if (!Number.isSafeInteger(retentionMs) || retentionMs < 0
        || !Number.isSafeInteger(batchSize) || batchSize < 1
        || batchSize > MAX_SESSION_PURGE_BATCH_SIZE) {
        throw new TypeError('Invalid session maintenance configuration');
    }

    return {
        async purgeOldSessions(now = Date.now()) {
            if (!Number.isSafeInteger(now) || now < 0) {
                throw new TypeError('Invalid purge timestamp');
            }
            const cutoff = now - retentionMs;
            const deleted = await db.withTransaction((transaction) =>
                repositories.purgeOldAuthSessions(transaction, cutoff, batchSize));
            return { deleted, cutoff };
        },
    };
}

function createAuthenticationService(db, { emailOutboxService } = {}) {
    const emailOutbox = emailOutboxService || createEmailOutboxService(db);

    async function issueToken(database, user) {
        const token = crypto.randomBytes(32).toString('base64url');
        const expiresAt = Date.now() + AUTH_TOKEN_TTL_MS;
        await repositories.createAuthSession(
            database,
            digestBearerToken(token),
            user.id,
            expiresAt,
        );
        return {
            access_token: token,
            token_type: 'Bearer',
            expires_at: new Date(expiresAt).toISOString(),
            user: {
                id: user.id,
                name: user.name,
                email: user.email,
                role: user.role,
            },
        };
    }

    return {
        async register(rawInput) {
            const input = validateAccountFields(rawInput, { registration: true });
            emailOutbox.ensureReady();
            const passwordHash = await hashPassword(input.password);
            const verificationToken = crypto.randomBytes(32).toString('base64url');
            const verificationExpiresAt = Date.now() + EMAIL_VERIFICATION_TOKEN_TTL_MS;

            await db.withTransaction(async (transaction) => {
                if (await repositories.findUserByEmail(transaction, input.email)) return;

                let userId;
                try {
                    userId = await repositories.createUser(transaction, {
                        name: input.name,
                        email: input.email,
                        passwordHash,
                    });
                } catch (error) {
                    if (error && String(error.code || '').startsWith('SQLITE_CONSTRAINT')) return;
                    throw error;
                }

                await repositories.createEmailVerificationToken(
                    transaction,
                    digestBearerToken(verificationToken),
                    userId,
                    verificationExpiresAt,
                );
                await emailOutbox.enqueue(transaction, {
                    userId,
                    email: input.email,
                    token: verificationToken,
                });
            });

            return {
                message: 'Se o endereço puder ser cadastrado, as instruções de verificação serão enviadas.',
            };
        },

        async verifyEmail(rawInput) {
            if (!hasOnlyKeys(rawInput, new Set(['token']))
                || typeof rawInput.token !== 'string'
                || !/^[A-Za-z0-9_-]{43}$/.test(rawInput.token)) {
                throw new AppError(400, 'Link de verificação inválido ou expirado');
            }

            const now = Date.now();
            const tokenDigest = digestBearerToken(rawInput.token);
            const verified = await db.withTransaction(async (transaction) => {
                const verification = await repositories.findEmailVerificationToken(
                    transaction,
                    tokenDigest,
                    now,
                );
                if (!verification) return false;
                const consumed = await repositories.consumeEmailVerificationToken(
                    transaction,
                    tokenDigest,
                    now,
                );
                if (!consumed) return false;
                return repositories.markUserEmailVerified(
                    transaction,
                    verification.user_id,
                    new Date(now).toISOString(),
                );
            });

            if (!verified) throw new AppError(400, 'Link de verificação inválido ou expirado');
            return { message: 'E-mail confirmado. Faça login para continuar.' };
        },

        async login(rawInput) {
            const input = validateAccountFields(rawInput, { registration: false });
            const user = await repositories.findUserByEmail(db, input.email);
            if (!user || !(await verifyPassword(input.password, user.pass))) {
                throw new AppError(401, 'Credenciais inválidas');
            }
            if (user.is_active !== 1 || !['user', 'admin'].includes(user.role)
                || !user.email_verified_at) {
                throw new AppError(401, 'Credenciais inválidas');
            }

            return db.withTransaction((transaction) => issueToken(transaction, user));
        },

        async logout(tokenDigest) {
            await repositories.revokeAuthSession(db, tokenDigest, Date.now());
        },
    };
}

function createDemoPaymentProcessor() {
    const authorizations = new Map();
    const captures = new Map();

    return {
        enabled: true,
        mode: 'demo',
        async reconcileAuthorization({ idempotencyKey }) {
            return authorizations.get(idempotencyKey) || { status: 'NOT_FOUND' };
        },
        async authorize({ card, idempotencyKey }) {
            if (!authorizations.has(idempotencyKey)) {
                const authorizationId = `demo-${crypto.createHash('sha256')
                    .update(idempotencyKey).digest('hex').slice(0, 24)}`;
                authorizations.set(idempotencyKey, {
                    status: card.startsWith('4') ? 'AUTHORIZED' : 'DECLINED',
                    authorizationId,
                });
            }
            return authorizations.get(idempotencyKey);
        },
        async reconcileCapture({ idempotencyKey }) {
            return captures.get(idempotencyKey) || { status: 'NOT_FOUND' };
        },
        async capture({ idempotencyKey }) {
            if (!captures.has(idempotencyKey)) {
                captures.set(idempotencyKey, { status: 'CAPTURED' });
            }
            return captures.get(idempotencyKey);
        },
    };
}

function createPaymentProcessor(paymentMode = 'disabled') {
    if (paymentMode === 'demo') return createDemoPaymentProcessor();

    return {
        enabled: false,
        async reconcileAuthorization() {
            return { status: 'UNKNOWN' };
        },
        async authorize() {
            throw new AppError(503, 'Processamento de pagamento não configurado');
        },
        async reconcileCapture() {
            return { status: 'UNKNOWN' };
        },
        async capture() {
            throw new AppError(503, 'Processamento de pagamento não configurado');
        },
    };
}

function createCheckoutService(
    db,
    paymentProcessor = createPaymentProcessor(),
    { idempotencySecret } = {},
) {
    const configuredSecret = typeof idempotencySecret === 'string'
        && Buffer.byteLength(idempotencySecret, 'utf8') >= 32
        ? idempotencySecret
        : null;
    const hmac = configuredSecret
        ? (value) => crypto.createHmac('sha256', configuredSecret).update(value).digest('hex')
        : null;

    function pendingResult(attempt) {
        return { pending: true, attemptId: attempt.id, state: attempt.state };
    }

    async function persistState(attemptId, state, authorizationId = null) {
        return repositories.updateCheckoutAttemptState(
            db,
            attemptId,
            state,
            authorizationId,
            Date.now(),
        );
    }

    async function retainUnknown(attempt, state, authorizationId = null) {
        try {
            await persistState(attempt.id, state, authorizationId);
        } catch (_error) {
            // The previously committed pending state remains the conservative recovery point.
        }
        return pendingResult({ ...attempt, state });
    }

    async function processAttempt(attempt, card) {
        if (attempt.state === 'CAPTURED') {
            return { completed: true, enrollmentId: attempt.enrollment_id };
        }
        if (attempt.state === 'DECLINED') throw new AppError(400, 'Pagamento recusado');
        if (attempt.state === 'REVIEW_REQUIRED') return pendingResult(attempt);

        let state = attempt.state;
        let authorizationId = attempt.authorization_id;
        const authorizationKey = `checkout:${attempt.id}:authorize`;
        const captureKey = `checkout:${attempt.id}:capture`;

        if (state === 'AUTHORIZATION_PENDING' || state === 'AUTHORIZATION_UNKNOWN') {
            let authorization;
            try {
                authorization = await paymentProcessor.reconcileAuthorization({
                    idempotencyKey: authorizationKey,
                    authorizationId,
                });
                if (authorization?.status === 'NOT_FOUND') {
                    authorization = await paymentProcessor.authorize({
                        card,
                        amountCents: attempt.amount_cents,
                        currency: 'BRL',
                        idempotencyKey: authorizationKey,
                    });
                }
            } catch (_error) {
                return retainUnknown(attempt, 'AUTHORIZATION_UNKNOWN');
            }

            if (authorization?.status === 'DECLINED') {
                try {
                    await persistState(attempt.id, 'DECLINED');
                } catch (_error) {
                    return pendingResult({ ...attempt, state: 'AUTHORIZATION_UNKNOWN' });
                }
                throw new AppError(400, 'Pagamento recusado');
            }
            if (authorization?.status !== 'AUTHORIZED'
                || typeof authorization.authorizationId !== 'string'
                || authorization.authorizationId.length === 0) {
                return retainUnknown(attempt, 'AUTHORIZATION_UNKNOWN');
            }

            authorizationId = authorization.authorizationId;
            try {
                await persistState(attempt.id, 'AUTHORIZED', authorizationId);
            } catch (_error) {
                return pendingResult({ ...attempt, state: 'AUTHORIZATION_UNKNOWN' });
            }
            state = 'AUTHORIZED';
        }

        if (state === 'AUTHORIZED') {
            try {
                await persistState(attempt.id, 'CAPTURE_PENDING', authorizationId);
            } catch (_error) {
                return pendingResult({ ...attempt, state: 'AUTHORIZED' });
            }
            state = 'CAPTURE_PENDING';
        }

        if (state === 'CAPTURE_PENDING' || state === 'CAPTURE_UNKNOWN') {
            let capture;
            try {
                capture = await paymentProcessor.reconcileCapture({
                    authorizationId,
                    idempotencyKey: captureKey,
                });
                if (capture?.status === 'NOT_FOUND') {
                    capture = await paymentProcessor.capture({
                        authorizationId,
                        amountCents: attempt.amount_cents,
                        currency: 'BRL',
                        idempotencyKey: captureKey,
                    });
                }
            } catch (_error) {
                return retainUnknown(attempt, 'CAPTURE_UNKNOWN', authorizationId);
            }

            if (capture?.status === 'DECLINED') {
                try {
                    await persistState(attempt.id, 'REVIEW_REQUIRED', authorizationId);
                } catch (_error) {
                    return pendingResult({ ...attempt, state: 'CAPTURE_UNKNOWN' });
                }
                return pendingResult({ ...attempt, state: 'REVIEW_REQUIRED' });
            }
            if (capture?.status !== 'CAPTURED') {
                return retainUnknown(attempt, 'CAPTURE_UNKNOWN', authorizationId);
            }

            try {
                const completed = await db.withTransaction((transaction) =>
                    repositories.completeCapturedCheckout(transaction, attempt.id, Date.now()));
                if (completed) return { completed: true, enrollmentId: completed.enrollmentId };
            } catch (_error) {
                // Capture is confirmed; retry/reconciliation can safely finish the local transaction.
            }
            let current;
            try {
                current = await repositories.findCheckoutAttemptByKey(
                    db,
                    attempt.user_id,
                    attempt.idempotency_key_digest,
                );
            } catch (_error) {
                current = null;
            }
            return pendingResult(current || { ...attempt, state: 'CAPTURE_PENDING' });
        }

        return pendingResult({ ...attempt, state });
    }

    return {
        async checkout(rawInput, authenticatedUserId, rawIdempotencyKey) {
            const input = validateCheckout(rawInput || {});
            if (!Number.isSafeInteger(authenticatedUserId) || authenticatedUserId <= 0) {
                throw new AppError(401, 'Autenticação necessária');
            }
            if (!paymentProcessor || paymentProcessor.enabled !== true) {
                throw new AppError(503, 'Processamento de pagamento não configurado');
            }
            const idempotencyKey = validateIdempotencyKey(rawIdempotencyKey);
            if (!hmac) {
                throw new AppError(503, 'Chave de idempotência de pagamento não configurada');
            }

            const idempotencyKeyDigest = hmac(`key:${authenticatedUserId}:${idempotencyKey}`);
            const requestFingerprint = hmac(JSON.stringify([
                authenticatedUserId,
                input.courseId,
                input.card,
            ]));
            let attempt;
            try {
                attempt = await db.withTransaction(async (transaction) => {
                    const existing = await repositories.findCheckoutAttemptByKey(
                        transaction,
                        authenticatedUserId,
                        idempotencyKeyDigest,
                    );
                    if (existing) {
                        if (existing.request_fingerprint !== requestFingerprint) {
                            throw new AppError(409, 'Chave de idempotência reutilizada com outros dados');
                        }
                        return existing;
                    }

                    const course = await repositories.findActiveCourse(transaction, input.courseId);
                    if (!course) throw new AppError(404, 'Curso não encontrado');
                    assertSafeCents(course.price_cents);
                    const now = Date.now();
                    const newAttempt = {
                        id: crypto.randomBytes(24).toString('base64url'),
                        userId: authenticatedUserId,
                        courseId: course.id,
                        idempotencyKeyDigest,
                        requestFingerprint,
                        amountCents: course.price_cents,
                        now,
                    };
                    await repositories.createCheckoutAttempt(transaction, newAttempt);
                    return repositories.findCheckoutAttemptByKey(
                        transaction,
                        authenticatedUserId,
                        idempotencyKeyDigest,
                    );
                });
            } catch (error) {
                if (!(error && String(error.message).includes(
                    'UNIQUE constraint failed: checkout_attempts.user_id',
                ))) throw error;
                attempt = await repositories.findCheckoutAttemptByKey(
                    db,
                    authenticatedUserId,
                    idempotencyKeyDigest,
                );
                if (!attempt || attempt.request_fingerprint !== requestFingerprint) {
                    throw new AppError(409, 'Chave de idempotência reutilizada com outros dados');
                }
            }

            return processAttempt(attempt, input.card);
        },

        async getAttemptStatus(attemptId, authenticatedUserId) {
            if (typeof attemptId !== 'string' || !/^[A-Za-z0-9_-]{32}$/.test(attemptId)) {
                throw new AppError(404, 'Tentativa de checkout não encontrada');
            }
            if (!Number.isSafeInteger(authenticatedUserId) || authenticatedUserId <= 0) {
                throw new AppError(401, 'Autenticação necessária');
            }
            const attempt = await repositories.findCheckoutAttemptById(
                db,
                attemptId,
                authenticatedUserId,
            );
            if (!attempt) throw new AppError(404, 'Tentativa de checkout não encontrada');
            assertSafeCents(attempt.amount_cents);
            return {
                attemptId: attempt.id,
                state: attempt.state,
                amount: centsToMajor(attempt.amount_cents),
                currency: attempt.currency,
                enrollmentId: attempt.enrollment_id,
            };
        },
    };
}

function parseBoundedInteger(value, fallback, maximum) {
    if (value === undefined) return fallback;
    const parsed = Number(value);
    if (!Number.isSafeInteger(parsed) || parsed < 0) {
        throw new AppError(400, 'Parâmetro de paginação inválido');
    }
    return Math.min(parsed, maximum);
}

function createReportService(db, config) {
    return {
        async getFinancialReport(query = {}) {
            const limit = parseBoundedInteger(query.limit, config.reportLimit, 100);
            const offset = parseBoundedInteger(query.offset, 0, 1000000);
            if (limit === 0) throw new AppError(400, 'O limite deve ser maior que zero');
            return repositories.getFinancialReport(db, {
                limit,
                offset,
                studentLimit: config.reportStudentLimit,
            });
        },
    };
}

module.exports = {
    AppError,
    createAuthenticationService,
    createCheckoutService,
    createDemoPaymentProcessor,
    createEmailOutboxService,
    createPaymentProcessor,
    createReportService,
    createSessionMaintenanceService,
    digestBearerToken,
    hashPassword,
    verifyPassword,
};
