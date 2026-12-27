const { AppError } = require('../errors');
class UserRepository {
  constructor(database) { this.db = database; }
  delete(id) {
    return this.db.transaction(async tx => {
      if (!await tx.get('SELECT id FROM users WHERE id=?', [id])) throw new AppError('Usuário não encontrado', 404);
      if (await tx.get('SELECT id FROM enrollments WHERE user_id=? LIMIT 1', [id])) throw new AppError('Usuário possui matrículas; exclusão restrita', 409);
      await tx.run('DELETE FROM users WHERE id=?', [id]);
    });
  }
}
module.exports = { UserRepository };
