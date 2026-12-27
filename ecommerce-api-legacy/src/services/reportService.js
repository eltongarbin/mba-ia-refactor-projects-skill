class ReportService {
  constructor(repository) { this.repo = repository; }
  async execute() {
    const report = new Map();
    for (const row of await this.repo.rows()) {
      if (!report.has(row.id)) report.set(row.id, { course: row.title, revenue: 0, students: [] });
      const course = report.get(row.id);
      if (row.enrollment_id !== null) {
        if (row.status === 'PAID') course.revenue += row.amount;
        course.students.push({ student: row.student || 'Unknown', paid: row.amount || 0 });
      }
    }
    return [...report.values()];
  }
}
module.exports = { ReportService };
