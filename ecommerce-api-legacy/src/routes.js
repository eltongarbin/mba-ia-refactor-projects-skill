const express = require('express');
const { createControllers } = require('./controllers');
const { createCheckoutService, createReportService } = require('./services');

function createApiRouter({ db, config, paymentProcessor }) {
    const router = express.Router();
    const controllers = createControllers({
        checkoutService: createCheckoutService(db, paymentProcessor),
        reportService: createReportService(db, config),
    });

    router.post('/checkout', controllers.checkout);
    router.get('/admin/financial-report', controllers.financialReport);
    router.delete('/users/:id', controllers.rejectUserDeletion);

    return router;
}

module.exports = { createApiRouter };
