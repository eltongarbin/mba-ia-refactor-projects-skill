const DEFAULT_POLL_INTERVAL_MS = 5000;
const MAX_POLL_INTERVAL_MS = 60 * 60 * 1000;

function reportWorkerError(error) {
    const code = error && typeof error.code === 'string' && /^[A-Z0-9_]+$/.test(error.code)
        ? error.code
        : 'OUTBOX_ERROR';
    console.error('email_outbox.dispatch_error', code);
}

function reportWorkerResult(result = {}) {
    const delivered = Number.isSafeInteger(result.delivered) ? result.delivered : 0;
    const failed = Number.isSafeInteger(result.failed) ? result.failed : 0;
    if (delivered > 0 || failed > 0) {
        console.info('email_outbox.batch', JSON.stringify({ delivered, failed }));
    }
}

function waitForNextRun(intervalMs, signal) {
    return new Promise((resolve) => {
        if (signal?.aborted) {
            resolve();
            return;
        }

        const timer = setTimeout(done, intervalMs);
        function done() {
            clearTimeout(timer);
            signal?.removeEventListener('abort', done);
            resolve();
        }
        signal?.addEventListener('abort', done, { once: true });
    });
}

async function runEmailOutboxWorker({
    emailOutboxService,
    signal,
    pollIntervalMs = DEFAULT_POLL_INTERVAL_MS,
    batchSize,
    onError = reportWorkerError,
    onResult = reportWorkerResult,
} = {}) {
    if (!emailOutboxService || typeof emailOutboxService.dispatchPending !== 'function') {
        throw new TypeError('An email outbox service is required');
    }
    if (!Number.isSafeInteger(pollIntervalMs) || pollIntervalMs < 1
        || pollIntervalMs > MAX_POLL_INTERVAL_MS) {
        throw new TypeError('Invalid email worker poll interval');
    }
    if (typeof onError !== 'function') throw new TypeError('onError must be a function');
    if (typeof onResult !== 'function') throw new TypeError('onResult must be a function');

    while (!signal?.aborted) {
        let result;
        try {
            result = await emailOutboxService.dispatchPending(batchSize);
        } catch (error) {
            onError(error);
        }
        if (result !== undefined) {
            try {
                onResult(result);
            } catch (error) {
                onError(error);
            }
        }
        if (!signal?.aborted) await waitForNextRun(pollIntervalMs, signal);
    }
}

module.exports = { runEmailOutboxWorker };
