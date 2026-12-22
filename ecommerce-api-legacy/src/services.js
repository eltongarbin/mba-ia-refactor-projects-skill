const crypto = require('node:crypto');
const repositories = require('./repositories');

class AppError extends Error {
    constructor(status, message) {
        super(message);
        this.name = 'AppError';
        this.status = status;
    }
}

function hashPassword(password) {
    const salt = crypto.randomBytes(16).toString('hex');
    const digest = crypto.scryptSync(password, salt, 64).toString('hex');
    return `scrypt$${salt}$${digest}`;
}

function verifyPassword(password, storedValue) {
    if (typeof storedValue !== 'string') return false;
    const [algorithm, salt, storedDigest] = storedValue.split('$');
    if (algorithm !== 'scrypt' || !salt || !storedDigest) return false;

    try {
        const expected = Buffer.from(storedDigest, 'hex');
        const actual = crypto.scryptSync(password, salt, expected.length);
        return expected.length === actual.length && crypto.timingSafeEqual(expected, actual);
    } catch (_error) {
        return false;
    }
}

function validateCheckout(input) {
    const name = typeof input.usr === 'string' ? input.usr.trim() : '';
    const email = typeof input.eml === 'string' ? input.eml.trim().toLowerCase() : '';
    const password = typeof input.pwd === 'string' ? input.pwd : '';
    const courseId = Number(input.c_id);
    const card = typeof input.card === 'string' ? input.card.trim() : '';

    if (!name || name.length > 120 || !/^\S+@\S+\.\S+$/.test(email) || email.length > 254
        || password.length < 8 || password.length > 256
        || !Number.isSafeInteger(courseId) || courseId <= 0
        || !/^\d{12,19}$/.test(card)) {
        throw new AppError(400, 'Dados inválidos para finalizar a compra');
    }

    return { name, email, password, courseId, card };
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
        async checkout(rawInput) {
            const input = validateCheckout(rawInput || {});
            return db.withTransaction(async (transaction) => {
                const course = await repositories.findActiveCourse(transaction, input.courseId);
                if (!course) throw new AppError(404, 'Curso não encontrado');

                const existingUser = await repositories.findUserByEmail(transaction, input.email);
                if (existingUser && !verifyPassword(input.password, existingUser.pass)) {
                    throw new AppError(401, 'Credenciais inválidas');
                }

                const payment = await paymentProcessor.charge({
                    card: input.card,
                    amount: Number(course.price),
                });
                if (!payment || payment.status !== 'PAID') {
                    throw new AppError(400, 'Pagamento recusado');
                }

                const userId = existingUser
                    ? existingUser.id
                    : await repositories.createUser(transaction, {
                        name: input.name,
                        email: input.email,
                        passwordHash: hashPassword(input.password),
                    });
                const enrollmentId = await repositories.createEnrollment(
                    transaction,
                    userId,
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
                    userId,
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
    createCheckoutService,
    createDemoPaymentProcessor,
    createPaymentProcessor,
    createReportService,
};
