// Compatibility export. Runtime configuration now comes from environment variables.
const { createConfig } = require('./config');

module.exports = { config: createConfig() };
