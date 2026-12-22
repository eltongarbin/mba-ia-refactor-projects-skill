// Backward-compatible composition entry point; route and domain logic live in focused modules.
const { createApp } = require('./app');

class AppManager {
    constructor(options = {}) {
        this.options = options;
    }

    createApplication() {
        return createApp(this.options);
    }
}

module.exports = AppManager;
