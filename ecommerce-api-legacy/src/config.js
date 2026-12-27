function createConfig(overrides = {}) {
    const port = Number(overrides.port ?? process.env.PORT ?? 3000);
    const reportLimit = Number(overrides.reportLimit ?? process.env.REPORT_LIMIT ?? 50);
    const reportStudentLimit = Number(overrides.reportStudentLimit ?? 100);
    const authRateLimitWindowMs = Number(
        overrides.authRateLimitWindowMs ?? process.env.AUTH_RATE_LIMIT_WINDOW_MS ?? 60000,
    );
    const authRateLimitMax = Number(
        overrides.authRateLimitMax ?? process.env.AUTH_RATE_LIMIT_MAX ?? 60,
    );
    const trustProxyHops = Number(
        overrides.trustProxyHops ?? process.env.TRUST_PROXY_HOPS ?? 0,
    );
    const databasePath = overrides.databasePath ?? process.env.DATABASE_PATH ?? ':memory:';
    const seedValue = overrides.seedDatabase ?? (process.env.SEED_DATABASE !== 'false');
    const paymentMode = overrides.paymentMode ?? process.env.PAYMENT_MODE ?? 'disabled';
    const paymentIdempotencySecret = overrides.paymentIdempotencySecret
        ?? process.env.PAYMENT_IDEMPOTENCY_SECRET
        ?? '';
    const environment = String(
        overrides.environment ?? process.env.NODE_ENV ?? '',
    ).trim().toLowerCase();

    if (!['disabled', 'demo'].includes(paymentMode)) {
        throw new Error('PAYMENT_MODE deve ser "disabled" ou "demo"');
    }
    if (paymentMode === 'demo' && !['development', 'test'].includes(environment)) {
        throw new Error('PAYMENT_MODE=demo só é permitido em desenvolvimento ou teste');
    }
    if (paymentMode === 'demo' && Buffer.byteLength(paymentIdempotencySecret, 'utf8') < 32) {
        throw new Error('PAYMENT_IDEMPOTENCY_SECRET deve ter pelo menos 32 bytes no modo demo');
    }

    return {
        port: Number.isInteger(port) && port > 0 && port <= 65535 ? port : 3000,
        databasePath: typeof databasePath === 'string' && databasePath.length > 0
            ? databasePath
            : ':memory:',
        seedDatabase: seedValue === true || seedValue === 1 || seedValue === 'true',
        paymentMode,
        paymentIdempotencySecret: typeof paymentIdempotencySecret === 'string'
            ? paymentIdempotencySecret
            : '',
        reportLimit: Number.isInteger(reportLimit) && reportLimit > 0
            ? Math.min(reportLimit, 100)
            : 50,
        reportStudentLimit: Number.isInteger(reportStudentLimit) && reportStudentLimit > 0
            ? Math.min(reportStudentLimit, 100)
            : 100,
        authRateLimitWindowMs: Number.isSafeInteger(authRateLimitWindowMs)
            && authRateLimitWindowMs > 0
            ? Math.min(authRateLimitWindowMs, 60 * 60 * 1000)
            : 60000,
        authRateLimitMax: Number.isSafeInteger(authRateLimitMax) && authRateLimitMax > 0
            ? Math.min(authRateLimitMax, 10000)
            : 60,
        trustProxyHops: Number.isSafeInteger(trustProxyHops)
            && trustProxyHops >= 0 && trustProxyHops <= 10
            ? trustProxyHops
            : 0,
    };
}

module.exports = { createConfig };
