const { Database } = require('./database');
const { assertSafeCents, decimalMajorToCentsHalfUp } = require('./money');

const MONEY_MIGRATION_VERSION = 'money-cents-v1';

async function tableColumns(db, tableName) {
    if (!['courses', 'payments'].includes(tableName)) {
        throw new TypeError('Unsupported migration table');
    }
    return db.all(`PRAGMA table_info(${tableName})`);
}

async function migrateMoney(db) {
    const initialCourses = await tableColumns(db, 'courses');
    const initialPayments = await tableColumns(db, 'payments');
    if (initialCourses.length === 0 || initialPayments.length === 0) {
        throw new Error('Money migration requires existing courses and payments tables');
    }

    const courseHasCents = initialCourses.some((column) => column.name === 'price_cents');
    const paymentHasCents = initialPayments.some((column) => column.name === 'amount_cents');
    if (courseHasCents !== paymentHasCents) {
        throw new Error('Partial money migration detected; manual review is required');
    }
    if (courseHasCents) {
        await db.withTransaction(async (transaction) => {
            const courses = await transaction.all('SELECT price_cents FROM courses');
            const payments = await transaction.all('SELECT amount_cents FROM payments');
            courses.forEach((row) => assertSafeCents(row.price_cents));
            payments.forEach((row) => assertSafeCents(row.amount_cents));

            await transaction.exec(`
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            `);
            await transaction.run(
                'INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)',
                [MONEY_MIGRATION_VERSION],
            );
        });
        return { changed: false, version: MONEY_MIGRATION_VERSION };
    }

    if (!initialCourses.some((column) => column.name === 'price')
        || !initialPayments.some((column) => column.name === 'amount')) {
        throw new Error('Legacy money columns are missing; manual review is required');
    }

    return db.withTransaction(async (transaction) => {
        const courses = await transaction.all('SELECT id, price FROM courses ORDER BY id');
        const payments = await transaction.all('SELECT id, amount FROM payments ORDER BY id');
        const convertedPrices = courses.map((row) => ({
            id: row.id,
            cents: decimalMajorToCentsHalfUp(row.price),
        }));
        const convertedPayments = payments.map((row) => ({
            id: row.id,
            cents: decimalMajorToCentsHalfUp(row.amount),
        }));

        await transaction.exec(`
            ALTER TABLE courses ADD COLUMN price_cents INTEGER
                CHECK (price_cents IS NULL OR price_cents >= 0);
            ALTER TABLE payments ADD COLUMN amount_cents INTEGER
                CHECK (amount_cents IS NULL OR amount_cents >= 0);
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        `);

        for (const row of convertedPrices) {
            const result = await transaction.run(
                'UPDATE courses SET price_cents = ? WHERE id = ?',
                [row.cents, row.id],
            );
            if (result.changes !== 1) throw new Error('Course changed during money migration');
        }
        for (const row of convertedPayments) {
            const result = await transaction.run(
                'UPDATE payments SET amount_cents = ? WHERE id = ?',
                [row.cents, row.id],
            );
            if (result.changes !== 1) throw new Error('Payment changed during money migration');
        }

        await transaction.run(
            'INSERT INTO schema_migrations (version) VALUES (?)',
            [MONEY_MIGRATION_VERSION],
        );
        return { changed: true, version: MONEY_MIGRATION_VERSION };
    });
}

async function main() {
    const databasePath = process.env.DATABASE_PATH;
    if (!databasePath || databasePath === ':memory:') {
        throw new Error('Set DATABASE_PATH to the existing database to migrate');
    }
    if (process.env.MONEY_MIGRATION_ACK !== 'I_HAVE_A_BACKUP_AND_APPROVAL') {
        throw new Error('Set MONEY_MIGRATION_ACK only after backup and operator approval');
    }

    const db = await Database.open(databasePath);
    try {
        const result = await migrateMoney(db);
        console.log(result.changed
            ? `Applied ${result.version}`
            : `${result.version} already applied`);
    } finally {
        await db.close();
    }
}

if (require.main === module) {
    main().catch((error) => {
        console.error('Money migration failed', error && error.code ? error.code : 'MIGRATION_ERROR');
        process.exitCode = 1;
    });
}

module.exports = { MONEY_MIGRATION_VERSION, migrateMoney };
