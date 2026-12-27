const crypto = require('node:crypto');
const { assertSafeCents, centsToMajor } = require('./money');

async function findActiveCourse(db, courseId) {
    return db.get(
        'SELECT id, title, price_cents FROM courses WHERE id = ? AND active = 1',
        [courseId],
    );
}

async function findUserByEmail(db, email) {
    return db.get(
        'SELECT id, name, email, pass, role, is_active, email_verified_at FROM users WHERE email = ?',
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

async function purgeOldAuthSessions(db, cutoff, limit) {
    const result = await db.run(`
        DELETE FROM auth_sessions
        WHERE token_digest IN (
            SELECT token_digest
            FROM auth_sessions
            WHERE CASE WHEN revoked_at IS NOT NULL THEN revoked_at ELSE expires_at END < ?
            ORDER BY CASE WHEN revoked_at IS NOT NULL THEN revoked_at ELSE expires_at END
            LIMIT ?
        )
    `, [cutoff, limit]);
    return result.changes;
}

async function createEmailVerificationToken(db, tokenDigest, userId, expiresAt) {
    await db.run(
        'INSERT INTO email_verification_tokens (token_digest, user_id, expires_at) VALUES (?, ?, ?)',
        [tokenDigest, userId, expiresAt],
    );
}

async function findEmailVerificationToken(db, tokenDigest, now) {
    return db.get(`
        SELECT user_id
        FROM email_verification_tokens
        WHERE token_digest = ? AND consumed_at IS NULL AND expires_at > ?
    `, [tokenDigest, now]);
}

async function consumeEmailVerificationToken(db, tokenDigest, now) {
    const result = await db.run(`
        UPDATE email_verification_tokens
        SET consumed_at = ?
        WHERE token_digest = ? AND consumed_at IS NULL AND expires_at > ?
    `, [now, tokenDigest, now]);
    return result.changes === 1;
}

async function markUserEmailVerified(db, userId, verifiedAt) {
    const result = await db.run(
        'UPDATE users SET email_verified_at = ? WHERE id = ? AND email_verified_at IS NULL',
        [verifiedAt, userId],
    );
    return result.changes === 1;
}

async function createEmailOutboxMessage(db, userId, encryptedPayload) {
    const result = await db.run(`
        INSERT INTO email_outbox (user_id, payload_iv, payload_tag, payload_ciphertext)
        VALUES (?, ?, ?, ?)
    `, [
        userId,
        encryptedPayload.iv,
        encryptedPayload.tag,
        encryptedPayload.ciphertext,
    ]);
    return result.lastID;
}

async function claimPendingEmailOutboxMessages(db, { limit, now, leaseMs, maxAttempts }) {
    return db.withTransaction(async (transaction) => {
        const candidates = await transaction.all(`
            SELECT id
            FROM email_outbox
            WHERE delivered_at IS NULL
              AND dead_lettered_at IS NULL
              AND attempts < ?
              AND next_attempt_at <= ?
              AND (lease_expires_at IS NULL OR lease_expires_at <= ?)
            ORDER BY id
            LIMIT ?
        `, [maxAttempts, now, now, limit]);
        const claimed = [];

        for (const candidate of candidates) {
            const leaseToken = crypto.randomUUID();
            const update = await transaction.run(`
                UPDATE email_outbox
                SET lease_token = ?, lease_expires_at = ?
                WHERE id = ?
                  AND delivered_at IS NULL
                  AND dead_lettered_at IS NULL
                  AND attempts < ?
                  AND next_attempt_at <= ?
                  AND (lease_expires_at IS NULL OR lease_expires_at <= ?)
            `, [leaseToken, now + leaseMs, candidate.id, maxAttempts, now, now]);
            if (update.changes !== 1) continue;

            const message = await transaction.get(`
                SELECT id, payload_iv, payload_tag, payload_ciphertext, lease_token, attempts
                FROM email_outbox WHERE id = ?
            `, [candidate.id]);
            if (message) claimed.push(message);
        }
        return claimed;
    });
}

async function markEmailOutboxMessageDelivered(db, id, leaseToken, deliveredAt) {
    const result = await db.run(`
        UPDATE email_outbox
        SET delivered_at = ?, payload_iv = NULL, payload_tag = NULL, payload_ciphertext = NULL,
            lease_token = NULL, lease_expires_at = NULL
        WHERE id = ? AND lease_token = ? AND delivered_at IS NULL
    `, [deliveredAt, id, leaseToken]);
    return result.changes === 1;
}

async function recordEmailOutboxFailure(
    db,
    id,
    leaseToken,
    { now, nextAttemptAt, maxAttempts },
) {
    const result = await db.run(`
        UPDATE email_outbox
        SET attempts = attempts + 1,
            next_attempt_at = CASE WHEN attempts + 1 >= ? THEN ? ELSE ? END,
            dead_lettered_at = CASE WHEN attempts + 1 >= ? THEN ? ELSE NULL END,
            lease_token = NULL,
            lease_expires_at = NULL
        WHERE id = ? AND lease_token = ? AND delivered_at IS NULL
    `, [maxAttempts, now, nextAttemptAt, maxAttempts, now, id, leaseToken]);
    return result.changes === 1;
}

async function createEnrollment(db, userId, courseId) {
    const result = await db.run(
        'INSERT INTO enrollments (user_id, course_id) VALUES (?, ?)',
        [userId, courseId],
    );
    return result.lastID;
}

async function createPayment(db, enrollmentId, amountCents, status) {
    assertSafeCents(amountCents);
    await db.run(
        'INSERT INTO payments (enrollment_id, amount, amount_cents, status) VALUES (?, ?, ?, ?)',
        [enrollmentId, centsToMajor(amountCents), amountCents, status],
    );
}

async function createCheckoutAttempt(db, attempt) {
    assertSafeCents(attempt.amountCents);
    await db.run(`
        INSERT INTO checkout_attempts (
            id, user_id, course_id, idempotency_key_digest, request_fingerprint,
            amount_cents, currency, state, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'BRL', 'AUTHORIZATION_PENDING', ?, ?)
    `, [
        attempt.id,
        attempt.userId,
        attempt.courseId,
        attempt.idempotencyKeyDigest,
        attempt.requestFingerprint,
        attempt.amountCents,
        attempt.now,
        attempt.now,
    ]);
}

async function findCheckoutAttemptByKey(db, userId, idempotencyKeyDigest) {
    return db.get(`
        SELECT * FROM checkout_attempts
        WHERE user_id = ? AND idempotency_key_digest = ?
    `, [userId, idempotencyKeyDigest]);
}

async function findCheckoutAttemptById(db, attemptId, userId) {
    return db.get(`
        SELECT id, user_id, course_id, amount_cents, currency, state,
               enrollment_id, created_at, updated_at
        FROM checkout_attempts
        WHERE id = ? AND user_id = ?
    `, [attemptId, userId]);
}

async function updateCheckoutAttemptState(db, attemptId, state, authorizationId = null, now) {
    const result = await db.run(`
        UPDATE checkout_attempts
        SET state = ?,
            authorization_id = COALESCE(?, authorization_id),
            updated_at = ?
        WHERE id = ?
    `, [state, authorizationId, now, attemptId]);
    return result.changes === 1;
}

async function completeCapturedCheckout(db, attemptId, now) {
    const attempt = await db.get('SELECT * FROM checkout_attempts WHERE id = ?', [attemptId]);
    if (!attempt) throw new Error('Checkout attempt not found');
    if (attempt.state === 'CAPTURED') return { enrollmentId: attempt.enrollment_id };
    if (!['CAPTURE_PENDING', 'CAPTURE_UNKNOWN'].includes(attempt.state)) return null;

    const enrollmentId = await createEnrollment(db, attempt.user_id, attempt.course_id);
    await createPayment(db, enrollmentId, attempt.amount_cents, 'PAID');
    await createAuditEntry(
        db,
        attempt.user_id,
        'checkout_completed',
        `enrollment_id=${enrollmentId};course_id=${attempt.course_id}`,
    );
    const result = await db.run(`
        UPDATE checkout_attempts
        SET state = 'CAPTURED', enrollment_id = ?, updated_at = ?
        WHERE id = ? AND state IN ('CAPTURE_PENDING', 'CAPTURE_UNKNOWN')
    `, [enrollmentId, now, attemptId]);
    if (result.changes !== 1) throw new Error('Checkout attempt changed during capture finalization');
    return { enrollmentId };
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
            SELECT sc.id AS course_id,
                   COUNT(e.id) AS total_students,
                   COALESCE(SUM(CASE WHEN p.status = 'PAID' THEN p.amount_cents ELSE 0 END), 0) AS revenue_cents
            FROM selected_courses sc
            LEFT JOIN enrollments e ON e.course_id = sc.id
            LEFT JOIN payments p ON p.enrollment_id = e.id
            GROUP BY sc.id
        ),
        selected_enrollments AS (
            SELECT sc.id AS course_id, e.id AS enrollment_id, e.user_id
            FROM selected_courses sc
            INNER JOIN enrollments e ON e.course_id = sc.id
            WHERE e.id IN (
                SELECT newest.id
                FROM enrollments newest
                WHERE newest.course_id = sc.id
                ORDER BY newest.id DESC
                LIMIT ?
            )
        )
        SELECT sc.id AS course_id,
               sc.title AS course_title,
               COALESCE(ct.total_students, 0) AS total_students,
               COALESCE(ct.revenue_cents, 0) AS revenue_cents,
               se.enrollment_id,
               u.name AS student_name,
               CASE WHEN p.status = 'PAID' THEN p.amount_cents ELSE 0 END AS paid_cents
        FROM selected_courses sc
        LEFT JOIN course_totals ct ON ct.course_id = sc.id
        LEFT JOIN selected_enrollments se ON se.course_id = sc.id
        LEFT JOIN users u ON u.id = se.user_id
        LEFT JOIN payments p ON p.enrollment_id = se.enrollment_id
        ORDER BY sc.id, se.enrollment_id DESC
    `, [limit, offset, studentLimit]);

    const courses = new Map();
    for (const row of rows) {
        let course = courses.get(row.course_id);
        if (!course) {
            const revenueCents = Number(row.revenue_cents);
            assertSafeCents(revenueCents);
            course = {
                course: row.course_title,
                revenue: centsToMajor(revenueCents),
                total_students: Number(row.total_students),
                students: [],
            };
            courses.set(row.course_id, course);
        }
        if (row.enrollment_id !== null) {
            const paidCents = Number(row.paid_cents);
            assertSafeCents(paidCents);
            course.students.push({
                student: row.student_name,
                paid: centsToMajor(paidCents),
            });
        }
    }

    return Array.from(courses.values(), (course) => ({
        ...course,
        students_truncated: course.total_students > course.students.length,
    }));
}

module.exports = {
    claimPendingEmailOutboxMessages,
    completeCapturedCheckout,
    consumeEmailVerificationToken,
    createAuditEntry,
    createAuthSession,
    createCheckoutAttempt,
    createEmailOutboxMessage,
    createEmailVerificationToken,
    createEnrollment,
    createPayment,
    createUser,
    findActiveCourse,
    findActiveSessionUser,
    findCheckoutAttemptById,
    findCheckoutAttemptByKey,
    findEmailVerificationToken,
    findUserByEmail,
    getFinancialReport,
    markEmailOutboxMessageDelivered,
    markUserEmailVerified,
    purgeOldAuthSessions,
    recordEmailOutboxFailure,
    revokeAuthSession,
    updateCheckoutAttemptState,
};
