function createConfig(overrides = {}) {
    const port = Number(overrides.port ?? process.env.PORT ?? 3000);
    const reportLimit = Number(overrides.reportLimit ?? process.env.REPORT_LIMIT ?? 50);
    const reportStudentLimit = Number(overrides.reportStudentLimit ?? 100);
    const databasePath = overrides.databasePath ?? process.env.DATABASE_PATH ?? ':memory:';
    const seedValue = overrides.seedDatabase ?? (process.env.SEED_DATABASE !== 'false');
    const paymentMode = overrides.paymentMode ?? process.env.PAYMENT_MODE ?? 'disabled';

    if (!['disabled', 'demo'].includes(paymentMode)) {
        throw new Error('PAYMENT_MODE deve ser "disabled" ou "demo"');
    }

    return {
        port: Number.isInteger(port) && port > 0 && port <= 65535 ? port : 3000,
        databasePath: typeof databasePath === 'string' && databasePath.length > 0
            ? databasePath
            : ':memory:',
        seedDatabase: seedValue === true || seedValue === 1 || seedValue === 'true',
        paymentMode,
        reportLimit: Number.isInteger(reportLimit) && reportLimit > 0
            ? Math.min(reportLimit, 100)
            : 50,
        reportStudentLimit: Number.isInteger(reportStudentLimit) && reportStudentLimit > 0
            ? Math.min(reportStudentLimit, 100)
            : 100,
    };
}

module.exports = { createConfig };
