const { AppError } = require('../errors');
const { checkout } = require('../validation');
const { hashPassword, verifyPassword } = require('../security');

// Demonstration only: no network, card storage or real charge.
class DemoPaymentGateway {
  async approve(card) { return card.startsWith('4'); }
}
class CheckoutService {
  constructor(repository, gateway) { this.repo = repository; this.gateway = gateway; }
  async execute(data) {
    const input = checkout(data);
    return this.repo.transaction(async tx => {
      const course = await this.repo.course(tx, input.courseId);
      if (!course) throw new AppError('Curso não encontrado', 404);
      let user = await this.repo.user(tx, input.email);
      if (user && !await verifyPassword(input.password, user.pass)) throw new AppError('Credenciais inválidas; senha legada requer reset', 401);
      if (!await this.gateway.approve(input.card)) throw new AppError('Pagamento recusado');
      if (!user) user = await this.repo.createUser(tx, input.name, input.email, await hashPassword(input.password));
      const enrollment = await this.repo.enroll(tx, user.id, course.id);
      await this.repo.pay(tx, enrollment.id, course.price);
      await this.repo.audit(tx, user.id, course.id);
      return { msg: 'Sucesso', enrollment_id: enrollment.id };
    });
  }
}
module.exports = { CheckoutService, DemoPaymentGateway };
