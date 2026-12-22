function asyncRoute(handler) {
    return (req, res, next) => {
        Promise.resolve(handler(req, res, next)).catch(next);
    };
}

function createControllers({ checkoutService, reportService }) {
    return {
        checkout: asyncRoute(async (req, res) => {
            const result = await checkoutService.checkout(req.body);
            res.status(200).json({
                msg: 'Sucesso',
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
