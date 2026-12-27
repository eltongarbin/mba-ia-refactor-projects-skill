class CheckoutRepository {
  constructor(database) { this.db = database; }
  transaction(work) { return this.db.transaction(work); }
  course(tx, id) { return tx.get('SELECT * FROM courses WHERE id=? AND active=1', [id]); }
  user(tx, email) { return tx.get('SELECT * FROM users WHERE email=?', [email]); }
  createUser(tx, name, email, hash) { return tx.run('INSERT INTO users (name,email,pass) VALUES (?,?,?)', [name, email, hash]); }
  enroll(tx, userId, courseId) { return tx.run('INSERT INTO enrollments (user_id,course_id) VALUES (?,?)', [userId, courseId]); }
  pay(tx, enrollmentId, amount) { return tx.run('INSERT INTO payments (enrollment_id,amount,status) VALUES (?,?,?)', [enrollmentId, amount, 'PAID']); }
  audit(tx, userId, courseId) { return tx.run("INSERT INTO audit_logs (action,created_at) VALUES (?,datetime('now'))", [`Checkout curso ${courseId} por ${userId}`]); }
}
module.exports = { CheckoutRepository };
