const { randomBytes, scrypt, timingSafeEqual } = require('node:crypto');
const { promisify } = require('node:util');
const derive = promisify(scrypt);
const { AppError } = require('./errors');

async function hashPassword(password) {
  const salt = randomBytes(16).toString('hex');
  const key = await derive(password, salt, 64);
  return `scrypt:${salt}:${key.toString('hex')}`;
}
async function verifyPassword(password, encoded) {
  const [algorithm, salt, digest] = encoded.split(':');
  if (algorithm !== 'scrypt' || !salt || !/^[0-9a-f]{128}$/.test(digest || '')) return false;
  const key = await derive(password, salt, 64);
  return timingSafeEqual(key, Buffer.from(digest, 'hex'));
}
function requireAdmin(config) {
  return (req, res, next) => {
    const header = req.get('Authorization') || '';
    if (!header.startsWith('Bearer ')) return next(new AppError('Autenticação obrigatória', 401));
    const supplied = Buffer.from(header.slice(7));
    const expected = Buffer.from(config.adminToken);
    if (supplied.length !== expected.length || !timingSafeEqual(supplied, expected)) return next(new AppError('Acesso negado', 403));
    next();
  };
}
module.exports = { hashPassword, verifyPassword, requireAdmin };
