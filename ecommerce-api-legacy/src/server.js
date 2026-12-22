const { createApp } = require('./app');
const { createConfig } = require('./config');

async function start() {
    const config = createConfig();
    const app = await createApp({ config });
    const server = app.listen(config.port, () => {
        console.log(`API pronta na porta ${config.port}`);
    });

    const shutdown = () => {
        server.close(async () => {
            await app.locals.database.close();
            process.exit(0);
        });
    };

    process.once('SIGINT', shutdown);
    process.once('SIGTERM', shutdown);
    return server;
}

if (require.main === module) {
    start().catch((error) => {
        console.error('Não foi possível iniciar a API', error && error.code ? error.code : 'STARTUP_ERROR');
        process.exitCode = 1;
    });
}

module.exports = { start };
