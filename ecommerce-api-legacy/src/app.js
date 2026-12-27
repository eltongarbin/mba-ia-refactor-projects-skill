const express = require('express');
const { settings } = require('./config');
const { Database } = require('./models/database');
const { CheckoutRepository } = require('./models/checkoutRepository');
const { ReportRepository } = require('./models/reportRepository');
const { UserRepository } = require('./models/userRepository');
const { CheckoutService, DemoPaymentGateway } = require('./services/checkoutService');
const { ReportService } = require('./services/reportService');
const { routes } = require('./routes');
const { errors, AppError } = require('./errors');
const { hashPassword } = require('./security');

async function createApp(overrides = {}, dependencies = {}) {
  const config = settings(overrides);
  const db = dependencies.database || new Database(config.database);
  try {
    await db.init();
    if (config.seed) {
      if (typeof config.demoPassword !== 'string' || config.demoPassword.length < 8) throw new Error('DEMO_PASSWORD deve ter >=8 caracteres');
      const hash = await hashPassword(config.demoPassword);
      await db.transaction(async tx => {
        if (!await tx.get('SELECT id FROM courses LIMIT 1')) {
          await tx.run("INSERT INTO courses (title,price,active) VALUES (?, ?, 1), (?, ?, 1)", ['Clean Architecture', 997, 'Docker', 497]);
        }
        if (!await tx.get('SELECT id FROM users WHERE email=?', ['leonan@fullcycle.com.br'])) {
          await tx.run('INSERT INTO users (name,email,pass) VALUES (?,?,?)', ['Leonan', 'leonan@fullcycle.com.br', hash]);
        }
      });
    }
    const checkoutRepo = dependencies.checkoutRepository || new CheckoutRepository(db);
    const app = express();
    app.disable('x-powered-by');
    app.use(express.json({ limit: '64kb' }));
    app.use(routes(config, new CheckoutService(checkoutRepo, dependencies.gateway || new DemoPaymentGateway()),
      new ReportService(new ReportRepository(db)), new UserRepository(db)));
    app.use((req, res, next) => next(new AppError('Não encontrado', 404)));
    app.use(errors);
    return { app, db, config };
  } catch (error) {
    await db.close();
    throw error;
  }
}

async function start() {
  const { app, db, config } = await createApp();
  const server = app.listen(config.port, config.host, () => console.log(`LMS pronto em ${config.host}:${server.address().port} (pagamento simulado)`));
  const stop = () => server.close(() => db.close().then(() => process.exit(0)));
  process.once('SIGTERM', stop);
  process.once('SIGINT', stop);
  return server;
}
if (require.main === module) start().catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { createApp, start };
