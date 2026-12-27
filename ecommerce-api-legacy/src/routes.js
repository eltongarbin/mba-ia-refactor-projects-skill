const express = require('express');
const repositories = require('./repositories');
const { createControllers } = require('./controllers');
const {
    AppError,
    createAuthenticationService,
    createCheckoutService,
    createReportService,
    digestBearerToken,
} = require('./services');

function createAuthenticationMiddleware(db) {
    return (req, _res, next) => {
        Promise.resolve().then(async () => {
            const authorization = req.get('authorization') || '';
            const match = /^Bearer ([A-Za-z0-9_-]{43})$/.exec(authorization);
            if (!match || Buffer.from(match[1], 'base64url').length !== 32) {
                throw new AppError(401, 'Autenticação necessária');
            }

            const tokenDigest = digestBearerToken(match[1]);
            const user = await repositories.findActiveSessionUser(db, tokenDigest, Date.now());
            if (!user) throw new AppError(401, 'Autenticação necessária');
            req.auth = { tokenDigest, user };
        }).then(() => next()).catch(next);
    };
}

function requireAdmin(req, _res, next) {
    if (req.auth.user.role !== 'admin') {
        next(new AppError(403, 'Acesso restrito a administradores'));
        return;
    }
    next();
}

function createAuthRateLimiter({ windowMs, maxRequests }) {
    const requestsByIp = new Map();
    const maximumTrackedIps = 10000;

    return (req, res, next) => {
        const now = Date.now();
        const key = req.ip || req.socket.remoteAddress || 'unknown';
        let entry = requestsByIp.get(key);

        if (!entry || entry.resetAt <= now) {
            if (!entry && requestsByIp.size >= maximumTrackedIps) {
                for (const [ip, current] of requestsByIp) {
                    if (current.resetAt <= now) requestsByIp.delete(ip);
                }
                if (requestsByIp.size >= maximumTrackedIps) {
                    const earliestReset = Math.min(
                        ...Array.from(requestsByIp.values(), (current) => current.resetAt),
                    );
                    const retryAfterSeconds = Math.max(1, Math.ceil((earliestReset - now) / 1000));
                    res.set('Retry-After', String(retryAfterSeconds));
                    res.status(429).json({ msg: 'Muitas tentativas. Tente novamente mais tarde' });
                    return;
                }
            }
            entry = { count: 0, resetAt: now + windowMs };
        }

        if (entry.count >= maxRequests) {
            const retryAfterSeconds = Math.max(1, Math.ceil((entry.resetAt - now) / 1000));
            res.set('Retry-After', String(retryAfterSeconds));
            res.status(429).json({ msg: 'Muitas tentativas. Tente novamente mais tarde' });
            return;
        }

        entry.count += 1;
        requestsByIp.set(key, entry);
        next();
    };
}

function createApiRouter({ db, config, paymentProcessor, authenticationService }) {
    const router = express.Router();
    const controllers = createControllers({
        authenticationService: authenticationService || createAuthenticationService(db),
        checkoutService: createCheckoutService(db, paymentProcessor, {
            idempotencySecret: config.paymentIdempotencySecret,
        }),
        reportService: createReportService(db, config),
    });
    const limitAuthenticationRequests = createAuthRateLimiter({
        windowMs: config.authRateLimitWindowMs,
        maxRequests: config.authRateLimitMax,
    });

    router.get('/health', controllers.health);
    router.post('/register', limitAuthenticationRequests, express.json({ limit: '16kb' }), controllers.register);
    router.post('/verify-email', limitAuthenticationRequests, express.json({ limit: '16kb' }), controllers.verifyEmail);
    router.post('/login', limitAuthenticationRequests, express.json({ limit: '16kb' }), controllers.login);

    router.use(createAuthenticationMiddleware(db));
    router.use(express.json({ limit: '16kb' }));
    router.post('/logout', controllers.logout);
    router.use('/admin', requireAdmin);
    router.get('/admin/financial-report', controllers.financialReport);
    router.post('/checkout', controllers.checkout);
    router.get('/checkout/attempts/:attemptId', controllers.checkoutAttemptStatus);
    router.delete('/users/:id', controllers.rejectUserDeletion);

    return router;
}

module.exports = { createApiRouter };
