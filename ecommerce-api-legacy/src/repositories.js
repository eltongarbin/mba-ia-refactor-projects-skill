async function findActiveCourse(db, courseId) {
    return db.get(
        'SELECT id, title, price FROM courses WHERE id = ? AND active = 1',
        [courseId],
    );
}

async function findUserByEmail(db, email) {
    return db.get(
        'SELECT id, name, email, pass, role, is_active FROM users WHERE email = ?',
        [email],
    );
}

async function createUser(db, { name, email, passwordHash }) {
    const result = await db.run(
        'INSERT INTO users (name, email, pass) VALUES (?, ?, ?)',
        [name, email, passwordHash],
    );
    return result.lastID;
}

async function createAuthSession(db, tokenDigest, userId, expiresAt) {
    await db.run(
        'INSERT INTO auth_sessions (token_digest, user_id, expires_at) VALUES (?, ?, ?)',
        [tokenDigest, userId, expiresAt],
    );
}

async function findActiveSessionUser(db, tokenDigest, now) {
    return db.get(`
        SELECT u.id, u.name, u.email, u.role
        FROM auth_sessions s
        INNER JOIN users u ON u.id = s.user_id
        WHERE s.token_digest = ?
          AND s.revoked_at IS NULL
          AND s.expires_at > ?
          AND u.is_active = 1
          AND u.role IN ('user', 'admin')
    `, [tokenDigest, now]);
}

async function revokeAuthSession(db, tokenDigest, revokedAt) {
    await db.run(
        'UPDATE auth_sessions SET revoked_at = ? WHERE token_digest = ? AND revoked_at IS NULL',
        [revokedAt, tokenDigest],
    );
}

async function createEnrollment(db, userId, courseId) {
    const result = await db.run(
        'INSERT INTO enrollments (user_id, course_id) VALUES (?, ?)',
        [userId, courseId],
    );
    return result.lastID;
}

async function createPayment(db, enrollmentId, amount, status) {
    await db.run(
        'INSERT INTO payments (enrollment_id, amount, status) VALUES (?, ?, ?)',
        [enrollmentId, amount, status],
    );
}

async function createAuditEntry(db, userId, action, details) {
    await db.run(
        'INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)',
        [userId, action, details],
    );
}

async function getFinancialReport(db, { limit, offset, studentLimit }) {
    const rows = await db.all(`
        WITH selected_courses AS (
            SELECT id, title
            FROM courses
            ORDER BY id
            LIMIT ? OFFSET ?
        ),
        course_totals AS (
            SELECT e.course_id,
                   COUNT(e.id) AS total_students,
                   COALESCE(SUM(CASE WHEN p.status = 'PAID' THEN p.amount ELSE 0 END), 0) AS revenue
            FROM enrollments e
            LEFT JOIN payments p ON p.enrollment_id = e.id
            GROUP BY e.course_id
        ),
        ranked_enrollments AS (
            SELECT e.id AS enrollment_id,
                   e.course_id,
                   e.user_id,
                   ROW_NUMBER() OVER (
                       PARTITION BY e.course_id
                       ORDER BY e.id DESC
                   ) AS row_number
            FROM enrollments e
            INNER JOIN selected_courses sc ON sc.id = e.course_id
        )
        SELECT sc.id AS course_id,
               sc.title AS course_title,
               COALESCE(ct.total_students, 0) AS total_students,
               COALESCE(ct.revenue, 0) AS revenue,
               re.enrollment_id,
               u.name AS student_name,
               CASE WHEN p.status = 'PAID' THEN p.amount ELSE 0 END AS paid_amount
        FROM selected_courses sc
        LEFT JOIN course_totals ct ON ct.course_id = sc.id
        LEFT JOIN ranked_enrollments re
            ON re.course_id = sc.id AND re.row_number <= ?
        LEFT JOIN users u ON u.id = re.user_id
        LEFT JOIN payments p ON p.enrollment_id = re.enrollment_id
        ORDER BY sc.id, re.enrollment_id DESC
    `, [limit, offset, studentLimit]);

    const courses = new Map();
    for (const row of rows) {
        let course = courses.get(row.course_id);
        if (!course) {
            course = {
                course: row.course_title,
                revenue: Number(row.revenue),
                total_students: Number(row.total_students),
                students: [],
            };
            courses.set(row.course_id, course);
        }
        if (row.enrollment_id !== null) {
            course.students.push({
                student: row.student_name,
                paid: Number(row.paid_amount),
            });
        }
    }

    return Array.from(courses.values(), (course) => ({
        ...course,
        students_truncated: course.total_students > course.students.length,
    }));
}

module.exports = {
    createAuditEntry,
    createAuthSession,
    createEnrollment,
    createPayment,
    createUser,
    findActiveCourse,
    findActiveSessionUser,
    findUserByEmail,
    getFinancialReport,
    revokeAuthSession,
};
