const fs = require('node:fs');
const path = require('node:path');
const { Database } = require('./database');
const { createEmailOutboxService } = require('./services');
const { runEmailOutboxWorker } = require('./email-outbox-worker');

const DEFAULT_POLL_INTERVAL_MS = 5000;
const DEFAULT_BATCH_SIZE = 50;
const MAX_POLL_INTERVAL_MS = 60 * 60 * 1000;
const MAX_BATCH_SIZE = 100;

function workerConfigError(message) {
    const error = new Error(message);
    error.code = 'WORKER_CONFIG_INVALID';
    return error;
}

function parseBoundedInteger(value, name, fallback, minimum, maximum) {
    if (value === undefined || value === '') return fallback;
    const parsed = Number(value);
    if (!Number.isSafeInteger(parsed) || parsed < minimum || parsed > maximum) {
        throw workerConfigError(`${name} must be an integer from ${minimum} to ${maximum}`);
    }
    return parsed;
}

function readEmailOutboxWorkerConfig(env = process.env, cwd = process.cwd()) {
    const databasePath = typeof env.DATABASE_PATH === 'string' ? env.DATABASE_PATH.trim() : '';
    if (!databasePath || databasePath === ':memory:' || !path.isAbsolute(databasePath)) {
        throw workerConfigError('DATABASE_PATH must be an absolute path to a persistent SQLite file');
    }
    try {
        if (!fs.statSync(databasePath).isFile()) {
            throw workerConfigError('DATABASE_PATH must point to an existing SQLite file');
        }
    } catch (error) {
        if (error.code === 'WORKER_CONFIG_INVALID') throw error;
        throw workerConfigError('DATABASE_PATH must point to an existing SQLite file');
    }

    const encryptionKey = typeof env.EMAIL_OUTBOX_ENCRYPTION_KEY === 'string'
        ? env.EMAIL_OUTBOX_ENCRYPTION_KEY
        : '';
    if (!/^[A-Za-z0-9_-]{43}$/.test(encryptionKey)
        || Buffer.from(encryptionKey, 'base64url').length !== 32) {
        throw workerConfigError('EMAIL_OUTBOX_ENCRYPTION_KEY must be a 32-byte base64url key');
    }

    const adapterModule = typeof env.EMAIL_DELIVERY_ADAPTER_MODULE === 'string'
        ? env.EMAIL_DELIVERY_ADAPTER_MODULE.trim()
        : '';
    if (!adapterModule) {
        throw workerConfigError('EMAIL_DELIVERY_ADAPTER_MODULE is required');
    }

    return {
        databasePath,
        encryptionKey,
        adapterModulePath: path.resolve(cwd, adapterModule),
        pollIntervalMs: parseBoundedInteger(
            env.EMAIL_OUTBOX_POLL_INTERVAL_MS,
            'EMAIL_OUTBOX_POLL_INTERVAL_MS',
            DEFAULT_POLL_INTERVAL_MS,
            1,
            MAX_POLL_INTERVAL_MS,
        ),
        batchSize: parseBoundedInteger(
            env.EMAIL_OUTBOX_BATCH_SIZE,
            'EMAIL_OUTBOX_BATCH_SIZE',
            DEFAULT_BATCH_SIZE,
            1,
            MAX_BATCH_SIZE,
        ),
    };
}

async function loadEmailDeliveryAdapter(modulePath, loadModule = require) {
    const adapterModule = loadModule(modulePath);
    if (!adapterModule || typeof adapterModule.createEmailDeliveryAdapter !== 'function') {
        throw workerConfigError(
            'The email adapter module must export createEmailDeliveryAdapter()',
        );
    }

    const emailDelivery = await adapterModule.createEmailDeliveryAdapter();
    if (!emailDelivery || typeof emailDelivery.sendVerificationEmail !== 'function') {
        throw workerConfigError(
            'The email adapter must implement sendVerificationEmail(message)',
        );
    }
    return emailDelivery;
}

async function runEmailOutboxWorkerProcess({
    database,
    emailDelivery,
    encryptionKey,
    signal,
    pollIntervalMs = DEFAULT_POLL_INTERVAL_MS,
    batchSize = DEFAULT_BATCH_SIZE,
    onError,
    onResult,
} = {}) {
    if (!database || typeof database.initialize !== 'function') {
        throw new TypeError('A database is required for the email outbox worker');
    }
    if (!emailDelivery || typeof emailDelivery.sendVerificationEmail !== 'function') {
        throw new TypeError('An email delivery adapter is required for the email outbox worker');
    }

    await database.initialize({ seedDatabase: false });
    const emailOutboxService = createEmailOutboxService(database, {
        emailDelivery,
        encryptionKey,
    });
    await runEmailOutboxWorker({
        emailOutboxService,
        signal,
        pollIntervalMs,
        batchSize,
        onError,
        onResult,
    });
}

async function startEmailOutboxWorker({ env = process.env, signal } = {}) {
    const config = readEmailOutboxWorkerConfig(env);
    const emailDelivery = await loadEmailDeliveryAdapter(config.adapterModulePath);
    const database = await Database.open(config.databasePath);
    try {
        await runEmailOutboxWorkerProcess({
            database,
            emailDelivery,
            encryptionKey: config.encryptionKey,
            signal,
            pollIntervalMs: config.pollIntervalMs,
            batchSize: config.batchSize,
        });
    } finally {
        await database.close();
    }
}

async function main() {
    const controller = new AbortController();
    const abort = () => controller.abort();
    process.once('SIGINT', abort);
    process.once('SIGTERM', abort);
    console.info('Email outbox worker starting');
    try {
        await startEmailOutboxWorker({ signal: controller.signal });
    } catch (error) {
        const code = error && typeof error.code === 'string' && /^[A-Z0-9_]+$/.test(error.code)
            ? error.code
            : 'OUTBOX_WORKER_START_FAILED';
        console.error('Email outbox worker stopped after an error', code);
        process.exitCode = 1;
    } finally {
        process.removeListener('SIGINT', abort);
        process.removeListener('SIGTERM', abort);
        console.info('Email outbox worker stopped');
    }
}

if (require.main === module) {
    void main();
}

module.exports = {
    loadEmailDeliveryAdapter,
    readEmailOutboxWorkerConfig,
    runEmailOutboxWorkerProcess,
    startEmailOutboxWorker,
};
