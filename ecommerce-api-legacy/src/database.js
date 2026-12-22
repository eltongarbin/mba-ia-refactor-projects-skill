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
        await this.withTransaction(async (db) => {
            await db.exec(`
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    pass TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS courses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL UNIQUE,
                    price REAL NOT NULL CHECK (price >= 0),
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
                CREATE INDEX IF NOT EXISTS idx_enrollments_course_id_id
                    ON enrollments(course_id, id DESC);
                CREATE INDEX IF NOT EXISTS idx_payments_status_enrollment
                    ON payments(status, enrollment_id);
            `);

            if (seedDatabase) {
                await db.run(
                    'INSERT OR IGNORE INTO courses (title, price, active) VALUES (?, ?, 1)',
                    ['Introdução à arquitetura de software', 99.90],
                );
                await db.run(
                    'INSERT OR IGNORE INTO courses (title, price, active) VALUES (?, ?, 1)',
                    ['Fundamentos de APIs REST', 149.90],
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
