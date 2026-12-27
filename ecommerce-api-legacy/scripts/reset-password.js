// Explicit administrator operation for non-recoverable legacy pseudo-hashes.
const { Database } = require('../src/models/database');
const { settings } = require('../src/config');
const { hashPassword } = require('../src/security');

async function main() {
  const email = process.argv[2];
  const password = process.env.RESET_PASSWORD;
  if (!email || !password || password.length < 8) throw new Error('Informe email e RESET_PASSWORD com >=8 caracteres');
  const config = settings();
  const db = new Database(config.database);
  try {
    await db.init();
    await db.transaction(async tx => {
      const result = await tx.run('UPDATE users SET pass=? WHERE email=?', [await hashPassword(password), email.toLowerCase()]);
      if (result.changes !== 1) throw new Error('Usuário não encontrado');
    });
    console.log('Senha redefinida');
  } finally { await db.close(); }
}
if (require.main === module) main().catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { main };
