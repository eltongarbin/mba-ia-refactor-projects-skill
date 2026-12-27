const { DatabaseSync } = require('node:sqlite');

class Database {
  constructor(filename) {
    this.connection = new DatabaseSync(filename);
    this.tail = Promise.resolve();
    this.queryCount = 0;
  }
  async statement(method, sql, params) {
    this.queryCount++;
    try {
      const statement = this.connection.prepare(sql);
      const result = statement[method](...params);
      return method === 'run' ? { id: Number(result.lastInsertRowid), changes: Number(result.changes) } : result;
    } catch (error) {
      if ((error.errcode & 0xff) === 19) error.code = 'SQLITE_CONSTRAINT';
      throw error;
    }
  }
  run(sql, params = []) { return this.statement('run', sql, params); }
  get(sql, params = []) { return this.statement('get', sql, params); }
  all(sql, params = []) { return this.statement('all', sql, params); }
  exclusive(work) {
    // Queue a whole unit of work, including reads, to prevent transaction interleaving.
    const result = this.tail.then(work);
    this.tail = result.catch(() => {});
    return result;
  }
  transaction(work) {
    return this.exclusive(async () => {
      await this.run('BEGIN IMMEDIATE');
      try {
        const result = await work(this);
        await this.run('COMMIT');
        return result;
      } catch (error) {
        await this.run('ROLLBACK');
        throw error;
      }
    });
  }
  async init() {
    await this.run('PRAGMA foreign_keys = ON');
    await this.run('PRAGMA busy_timeout = 15000');
    for (const sql of [
      'CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, pass TEXT NOT NULL)',
      'CREATE TABLE IF NOT EXISTS courses (id INTEGER PRIMARY KEY, title TEXT NOT NULL, price REAL NOT NULL CHECK(price >= 0), active INTEGER NOT NULL)',
      'CREATE TABLE IF NOT EXISTS enrollments (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), course_id INTEGER NOT NULL REFERENCES courses(id))',
      'CREATE TABLE IF NOT EXISTS payments (id INTEGER PRIMARY KEY, enrollment_id INTEGER NOT NULL UNIQUE REFERENCES enrollments(id), amount REAL NOT NULL, status TEXT NOT NULL)',
      'CREATE TABLE IF NOT EXISTS audit_logs (id INTEGER PRIMARY KEY, action TEXT NOT NULL, created_at DATETIME NOT NULL)',
    ]) await this.run(sql);
  }
  async close() {
    await this.tail;
    this.connection.close();
  }
}
module.exports = { Database };
