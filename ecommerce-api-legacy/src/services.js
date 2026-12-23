const crypto = require('node:crypto');
const { promisify } = require('node:util');
const repositories = require('./repositories');

const scrypt = promisify(crypto.scrypt);
const AUTH_TOKEN_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const PASSWORD_MIN_LENGTH = 8;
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
        || password.length < PASSWORD_MIN_LENGTH || password.length > PASSWORD_MAX_LENGTH) {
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

function createAuthenticationService(db) {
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
            const passwordHash = await hashPassword(input.password);
            return db.withTransaction(async (transaction) => {
                if (await repositories.findUserByEmail(transaction, input.email)) {
                    throw new AppError(409, 'Não foi possível criar a conta');
                }

                let userId;
                try {
                    userId = await repositories.createUser(transaction, {
                        name: input.name,
                        email: input.email,
                        passwordHash,
                    });
                } catch (error) {
                    if (error && String(error.code || '').startsWith('SQLITE_CONSTRAINT')) {
                        throw new AppError(409, 'Não foi possível criar a conta');
                    }
                    throw error;
                }

                return issueToken(transaction, {
                    id: userId,
                    name: input.name,
                    email: input.email,
                    role: 'user',
                });
            });
        },

        async login(rawInput) {
            const input = validateAccountFields(rawInput, { registration: false });
            const user = await repositories.findUserByEmail(db, input.email);
            if (!user || !(await verifyPassword(input.password, user.pass))) {
                throw new AppError(401, 'Credenciais inválidas');
            }
            if (user.is_active !== 1 || !['user', 'admin'].includes(user.role)) {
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
    return {
        async charge({ card, amount }) {
            // Local demonstration only. A production deployment must inject a real provider.
            return {
                status: card.startsWith('4') ? 'PAID' : 'DENIED',
                amount,
            };
        },
    };
}

function createPaymentProcessor(paymentMode = 'disabled') {
    if (paymentMode === 'demo') return createDemoPaymentProcessor();

    return {
        async charge() {
            throw new AppError(503, 'Processamento de pagamento não configurado');
        },
    };
}

function createCheckoutService(db, paymentProcessor = createPaymentProcessor()) {
    return {
        async checkout(rawInput, authenticatedUserId) {
            const input = validateCheckout(rawInput || {});
            if (!Number.isSafeInteger(authenticatedUserId) || authenticatedUserId <= 0) {
                throw new AppError(401, 'Autenticação necessária');
            }

            return db.withTransaction(async (transaction) => {
                const course = await repositories.findActiveCourse(transaction, input.courseId);
                if (!course) throw new AppError(404, 'Curso não encontrado');

                const payment = await paymentProcessor.charge({
                    card: input.card,
                    amount: Number(course.price),
                });
                if (!payment || payment.status !== 'PAID') {
                    throw new AppError(400, 'Pagamento recusado');
                }

                const enrollmentId = await repositories.createEnrollment(
                    transaction,
                    authenticatedUserId,
                    course.id,
                );
                await repositories.createPayment(
                    transaction,
                    enrollmentId,
                    Number(course.price),
                    'PAID',
                );
                await repositories.createAuditEntry(
                    transaction,
                    authenticatedUserId,
                    'checkout_completed',
                    `enrollment_id=${enrollmentId};course_id=${course.id}`,
                );

                return { enrollmentId };
            });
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
    createPaymentProcessor,
    createReportService,
    digestBearerToken,
    hashPassword,
    verifyPassword,
};
