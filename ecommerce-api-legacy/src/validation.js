const { AppError } = require('./errors');
function positiveId(value) {
  const id = typeof value === 'string' && /^\d+$/.test(value) ? Number(value) : value;
  if (!Number.isSafeInteger(id) || id < 1) throw new AppError('ID inválido');
  return id;
}
function text(value, label, minimum = 1, maximum = 200) {
  if (typeof value !== 'string' || value.trim().length < minimum || value.trim().length > maximum) throw new AppError(`${label} inválido`);
  return value.trim();
}
function checkout(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) throw new AppError('Dados inválidos');
  const email = text(data.eml, 'Email', 3, 150).toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new AppError('Email inválido');
  const card = text(data.card, 'Cartão', 13, 19);
  if (!/^\d+$/.test(card)) throw new AppError('Cartão inválido');
  if (typeof data.pwd !== 'string' || data.pwd.length < 8 || data.pwd.length > 200) throw new AppError('Senha inválida');
  return { name: text(data.usr, 'Nome'), email, password: data.pwd, courseId: positiveId(data.c_id), card };
}
module.exports = { positiveId, checkout };
