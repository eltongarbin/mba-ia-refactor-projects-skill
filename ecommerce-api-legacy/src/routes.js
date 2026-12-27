const { Router } = require('express');
const { checkoutController } = require('./controllers/checkoutController');
const { adminController } = require('./controllers/adminController');
const { requireAdmin } = require('./security');
function routes(config, checkout, report, users) {
  const router = Router();
  const admin = adminController(report, users);
  router.post('/api/checkout', checkoutController(checkout));
  router.get('/api/admin/financial-report', requireAdmin(config), admin.report);
  router.delete('/api/users/:id', requireAdmin(config), admin.deleteUser);
  return router;
}
module.exports = { routes };
