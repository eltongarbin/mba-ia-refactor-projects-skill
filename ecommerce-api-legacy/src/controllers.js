function asyncRoute(handler) {
    return (req, res, next) => {
        Promise.resolve(handler(req, res, next)).catch(next);
    };
}

function createControllers({ authenticationService, checkoutService, reportService }) {
    return {
        health(_req, res) {
            res.status(200).json({ status: 'ok' });
        },

        register: asyncRoute(async (req, res) => {
            const result = await authenticationService.register(req.body);
            res.status(202).json(result);
        }),

        verifyEmail: asyncRoute(async (req, res) => {
            const result = await authenticationService.verifyEmail(req.body);
            res.status(200).json(result);
        }),

        login: asyncRoute(async (req, res) => {
            const result = await authenticationService.login(req.body);
            res.status(200).json(result);
        }),

        logout: asyncRoute(async (req, res) => {
            await authenticationService.logout(req.auth.tokenDigest);
            res.status(204).end();
        }),

        checkout: asyncRoute(async (req, res) => {
            const result = await checkoutService.checkout(
                req.body,
                req.auth.user.id,
                req.get('Idempotency-Key'),
            );
            if (result.pending) {
                res.set('Location', `/api/checkout/attempts/${result.attemptId}`);
                res.status(202).json({
                    msg: 'Pagamento em processamento',
                    attempt_id: result.attemptId,
                    state: result.state,
                });
                return;
            }
            res.status(200).json({
                msg: 'Sucesso',
                enrollment_id: result.enrollmentId,
            });
        }),

        checkoutAttemptStatus: asyncRoute(async (req, res) => {
            const result = await checkoutService.getAttemptStatus(
                req.params.attemptId,
                req.auth.user.id,
            );
            res.status(200).json({
                attempt_id: result.attemptId,
                state: result.state,
                amount: result.amount,
                currency: result.currency,
                enrollment_id: result.enrollmentId,
            });
        }),

        financialReport: asyncRoute(async (req, res) => {
            const report = await reportService.getFinancialReport(req.query);
            res.status(200).json(report);
        }),

        rejectUserDeletion(_req, res) {
            res.status(410).json({
                msg: 'Operação desativada',
            });
        },
    };
}

module.exports = { createControllers };
