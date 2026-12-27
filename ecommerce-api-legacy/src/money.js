const MAX_SAFE_CENTS = BigInt(Number.MAX_SAFE_INTEGER);

function decimalMajorToCentsHalfUp(value) {
    if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) {
        throw new TypeError('Invalid BRL amount');
    }

    const text = String(value);
    const match = /^(\d+)(?:\.(\d*))?(?:e([+-]?\d+))?$/i.exec(text);
    if (!match) throw new TypeError('Invalid BRL amount');

    const whole = match[1];
    const fraction = match[2] || '';
    const exponent = Number(match[3] || 0);
    const digits = BigInt(`${whole}${fraction}`);
    const centsScale = exponent - fraction.length + 2;
    let cents;

    if (centsScale >= 0) {
        cents = digits * (10n ** BigInt(centsScale));
    } else {
        const divisor = 10n ** BigInt(-centsScale);
        const quotient = digits / divisor;
        const remainder = digits % divisor;
        cents = quotient + (remainder * 2n >= divisor ? 1n : 0n);
    }

    if (cents > MAX_SAFE_CENTS) throw new RangeError('BRL amount exceeds safe integer cents');
    return Number(cents);
}

function centsToMajor(cents) {
    if (!Number.isSafeInteger(cents) || cents < 0) {
        throw new TypeError('Invalid BRL cents');
    }
    return cents / 100;
}

function assertSafeCents(cents) {
    if (!Number.isSafeInteger(cents) || cents < 0) {
        throw new TypeError('Invalid BRL cents');
    }
    return cents;
}

module.exports = {
    assertSafeCents,
    centsToMajor,
    decimalMajorToCentsHalfUp,
};
