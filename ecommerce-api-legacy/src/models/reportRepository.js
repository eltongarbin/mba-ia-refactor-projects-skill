class ReportRepository {
  constructor(database) { this.db = database; }
  rows() {
    return this.db.exclusive(() => this.db.all(`SELECT c.id, c.title, e.id AS enrollment_id,
      u.name AS student, p.amount, p.status FROM courses c
      LEFT JOIN enrollments e ON e.course_id=c.id LEFT JOIN users u ON u.id=e.user_id
      LEFT JOIN payments p ON p.enrollment_id=e.id ORDER BY c.id,e.id`));
  }
}
module.exports = { ReportRepository };
