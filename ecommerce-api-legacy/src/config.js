const path = require('node:path');

function settings(overrides = {}) {
  const config = {
    port: Number(process.env.PORT || 3000), host: process.env.HOST || '127.0.0.1',
    database: process.env.DATABASE || path.resolve(__dirname, '..', 'lms.db'),
    adminToken: process.env.ADMIN_TOKEN, seed: process.env.DEMO_SEED === '1',
    demoPassword: process.env.DEMO_PASSWORD, ...overrides,
  };
  if (!Number.isInteger(config.port) || config.port < 0 || config.port > 65535) throw new Error('PORT inválida');
  if (typeof config.adminToken !== 'string' || config.adminToken.length < 32) throw new Error('ADMIN_TOKEN deve ter >=32 caracteres');
  return config;
}
module.exports = { settings };
