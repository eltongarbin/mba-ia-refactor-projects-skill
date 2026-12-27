const sqlite3 = require('sqlite3').verbose();

class Database {
    constructor(connection) {
        this.connection = connection;
        this.transactionTail = Promise.resolve();
    }

    static open(filename) {
        return new Promise((resolve, reject) => {
            const connection = new sqlite3.Database(filename, (error) => {
                if (error) {
                    reject(error);
                    return;
                }
                resolve(new Database(connection));
            });
        });
    }

    exec(sql) {
        return new Promise((resolve, reject) => {
            this.connection.exec(sql, (error) => error ? reject(error) : resolve());
        });
    }

    run(sql, params = []) {
        return new Promise((resolve, reject) => {
            this.connection.run(sql, params, function onRun(error) {
                if (error) {
                    reject(error);
                    return;
                }
                resolve({ lastID: this.lastID, changes: this.changes });
            });
        });
    }

    get(sql, params = []) {
        return new Promise((resolve, reject) => {
            this.connection.get(sql, params, (error, row) => {
                if (error) {
                    reject(error);
                    return;
                }
                resolve(row);
            });
        });
    }

    all(sql, params = []) {
        return new Promise((resolve, reject) => {
            this.connection.all(sql, params, (error, rows) => {
                if (error) {
                    reject(error);
                    return;
                }
                resolve(rows);
            });
        });
    }

    withTransaction(work) {
        const executeTransaction = async () => {
            await this.exec('BEGIN IMMEDIATE');
            try {
                const result = await work(this);
                await this.exec('COMMIT');
                return result;
            } catch (error) {
                try {
                    await this.exec('ROLLBACK');
                } catch (_rollbackError) {
                    // Preserve the original failure; the connection will be closed by its owner.
                }
                throw error;
            }
        };

        const result = this.transactionTail.then(executeTransaction, executeTransaction);
        this.transactionTail = result.then(() => undefined, () => undefined);
        return result;
    }

    async initialize({ seedDatabase = true } = {}) {
        await this.exec('PRAGMA foreign_keys = ON');
        const existingCourses = await this.get(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'courses'",
        );
        if (existingCourses) {
            const courseColumns = await this.all('PRAGMA table_info(courses)');
            const paymentTable = await this.get(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'payments'",
            );
            const paymentColumns = paymentTable ? await this.all('PRAGMA table_info(payments)') : [];
            if (!courseColumns.some((column) => column.name === 'price_cents')
                || (paymentTable && !paymentColumns.some((column) => column.name === 'amount_cents'))) {
                const error = new Error(
                    'Explicit money migration required before opening this database',
                );
                error.code = 'MONEY_MIGRATION_REQUIRED';
                throw error;
            }
        }

        await this.withTransaction(async (db) => {
            await db.exec(`
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    pass TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                    email_verified_at TEXT
                );
                CREATE TABLE IF NOT EXISTS courses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL UNIQUE,
                    price REAL NOT NULL CHECK (price >= 0),
                    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
                    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
                );
                CREATE TABLE IF NOT EXISTS enrollments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    course_id INTEGER NOT NULL REFERENCES courses(id),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    enrollment_id INTEGER NOT NULL UNIQUE REFERENCES enrollments(id),
                    amount REAL NOT NULL CHECK (amount >= 0),
                    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
                    status TEXT NOT NULL CHECK (status IN ('PAID', 'DENIED')),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER REFERENCES users(id),
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_digest TEXT PRIMARY KEY CHECK (length(token_digest) = 64),
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    expires_at INTEGER NOT NULL,
                    revoked_at INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS email_verification_tokens (
                    token_digest TEXT PRIMARY KEY CHECK (length(token_digest) = 64),
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    expires_at INTEGER NOT NULL,
                    consumed_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS email_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    payload_iv TEXT,
                    payload_tag TEXT,
                    payload_ciphertext TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
                    next_attempt_at INTEGER NOT NULL DEFAULT 0,
                    lease_token TEXT,
                    lease_expires_at INTEGER,
                    dead_lettered_at INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    delivered_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS checkout_attempts (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    course_id INTEGER NOT NULL REFERENCES courses(id),
                    idempotency_key_digest TEXT NOT NULL,
                    request_fingerprint TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
                    currency TEXT NOT NULL CHECK (currency = 'BRL'),
                    state TEXT NOT NULL CHECK (state IN (
                        'AUTHORIZATION_PENDING', 'AUTHORIZATION_UNKNOWN', 'AUTHORIZED',
                        'CAPTURE_PENDING', 'CAPTURE_UNKNOWN', 'CAPTURED',
                        'DECLINED', 'REVIEW_REQUIRED'
                    )),
                    authorization_id TEXT,
                    enrollment_id INTEGER UNIQUE REFERENCES enrollments(id),
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    UNIQUE (user_id, idempotency_key_digest)
                );
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_email_outbox_pending
                    ON email_outbox(delivered_at, id);
                CREATE INDEX IF NOT EXISTS idx_enrollments_course_id_id
                    ON enrollments(course_id, id DESC);
                CREATE INDEX IF NOT EXISTS idx_payments_status_enrollment
                    ON payments(status, enrollment_id);
                CREATE INDEX IF NOT EXISTS idx_auth_sessions_user_id
                    ON auth_sessions(user_id, expires_at);
                CREATE INDEX IF NOT EXISTS idx_checkout_attempts_user_created
                    ON checkout_attempts(user_id, created_at DESC);
            `);

            const outboxColumns = await db.all('PRAGMA table_info(email_outbox)');
            const outboxColumnNames = new Set(outboxColumns.map((column) => column.name));
            const outboxAdditions = [
                ['next_attempt_at', 'INTEGER NOT NULL DEFAULT 0'],
                ['lease_token', 'TEXT'],
                ['lease_expires_at', 'INTEGER'],
                ['dead_lettered_at', 'INTEGER'],
            ];
            for (const [columnName, definition] of outboxAdditions) {
                if (!outboxColumnNames.has(columnName)) {
                    await db.exec(`ALTER TABLE email_outbox ADD COLUMN ${columnName} ${definition}`);
                }
            }
            await db.exec(`
                CREATE INDEX IF NOT EXISTS idx_email_outbox_claim
                    ON email_outbox(delivered_at, dead_lettered_at, next_attempt_at, lease_expires_at, id);
            `);
            const invalidCourseMoney = await db.get(`
                SELECT 1 AS invalid FROM courses
                WHERE typeof(price_cents) <> 'integer'
                   OR price_cents < 0
                   OR price_cents > 9007199254740991
                LIMIT 1
            `);
            const invalidPaymentMoney = await db.get(`
                SELECT 1 AS invalid FROM payments
                WHERE typeof(amount_cents) <> 'integer'
                   OR amount_cents < 0
                   OR amount_cents > 9007199254740991
                LIMIT 1
            `);
            if (invalidCourseMoney || invalidPaymentMoney) {
                const error = new Error('Invalid cent-based monetary data; explicit review required');
                error.code = 'MONEY_DATA_INVALID';
                throw error;
            }
            await db.run(
                'INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)',
                ['email-outbox-lease-v1'],
            );
            await db.run(
                'INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)',
                ['money-cents-v1'],
            );

            const userColumns = await db.all('PRAGMA table_info(users)');
            if (!userColumns.some((column) => column.name === 'role')) {
                await db.exec(`
                    ALTER TABLE users
                    ADD COLUMN role TEXT NOT NULL DEFAULT 'user'
                    CHECK (role IN ('user', 'admin'))
                `);
            }
            if (!userColumns.some((column) => column.name === 'is_active')) {
                await db.exec(`
                    ALTER TABLE users
                    ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1
                    CHECK (is_active IN (0, 1))
                `);
            }
            if (!userColumns.some((column) => column.name === 'email_verified_at')) {
                await db.exec('ALTER TABLE users ADD COLUMN email_verified_at TEXT');
                await db.run(
                    'UPDATE users SET email_verified_at = ? WHERE email_verified_at IS NULL',
                    [new Date().toISOString()],
                );
            }

            if (seedDatabase) {
                await db.run(
                    'INSERT OR IGNORE INTO courses (title, price, price_cents, active) VALUES (?, ?, ?, 1)',
                    ['Introdução à arquitetura de software', 99.90, 9990],
                );
                await db.run(
                    'INSERT OR IGNORE INTO courses (title, price, price_cents, active) VALUES (?, ?, ?, 1)',
                    ['Fundamentos de APIs REST', 149.90, 14990],
                );
            }
        });
    }

    close() {
        return new Promise((resolve, reject) => {
            this.connection.close((error) => error ? reject(error) : resolve());
        });
    }
}

module.exports = { Database };
