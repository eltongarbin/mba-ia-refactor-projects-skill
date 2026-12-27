class AppError extends Error {
  constructor(message, status = 400) { super(message); this.status = status; }
}
function errors(error, req, res, next) {
  if (res.headersSent) return next(error);
  if (error instanceof AppError) return res.status(error.status).json({ error: error.message });
  if (error.type === 'entity.parse.failed' || error.type === 'entity.too.large') return res.status(400).json({ error: 'JSON inválido' });
  if (error.code === 'SQLITE_CONSTRAINT') return res.status(409).json({ error: 'Conflito de dados' });
  // Do not log request bodies, payment data, credentials or SQL bindings.
  return res.status(500).json({ error: 'Erro interno' });
}
module.exports = { AppError, errors };
