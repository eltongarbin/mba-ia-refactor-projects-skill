const express = require('express');
const { createConfig } = require('./config');
const { Database } = require('./database');
const { createApiRouter } = require('./routes');
const {
    AppError,
    createAuthenticationService,
    createEmailOutboxService,
    createPaymentProcessor,
    createSessionMaintenanceService,
} = require('./services');

async function createApp(options = {}) {
    const config = createConfig(options.config || {});
    const db = options.db || await Database.open(config.databasePath);

    try {
        await db.initialize({ seedDatabase: config.seedDatabase });
    } catch (error) {
        if (!options.db) await db.close().catch(() => {});
        throw error;
    }

    const emailOutboxService = createEmailOutboxService(db, {
        emailDelivery: options.emailDelivery,
        encryptionKey: options.emailOutboxEncryptionKey ?? process.env.EMAIL_OUTBOX_ENCRYPTION_KEY,
    });
    const authenticationService = createAuthenticationService(db, { emailOutboxService });
    const sessionMaintenanceService = createSessionMaintenanceService(db);

    const app = express();
    app.disable('x-powered-by');
    app.set('trust proxy', config.trustProxyHops);
    app.use('/api', createApiRouter({
        db,
        config,
        authenticationService,
        paymentProcessor: options.paymentProcessor ?? createPaymentProcessor(config.paymentMode),
    }));

    app.use((error, _req, res, _next) => {
        if (error instanceof AppError) {
            res.status(error.status).json({ msg: error.message });
            return;
        }
        if (error && error.type === 'entity.parse.failed') {
            res.status(400).json({ msg: 'JSON inválido' });
            return;
        }

        // Log only stable error metadata, never request bodies or payment data.
        console.error('Falha interna na API', error && error.code ? error.code : 'INTERNAL_ERROR');
        res.status(500).json({ msg: 'Erro interno' });
    });

    app.locals.database = db;
    app.locals.config = config;
    app.locals.emailOutboxService = emailOutboxService;
    app.locals.sessionMaintenanceService = sessionMaintenanceService;
    return app;
}

module.exports = { createApp };
