const { positiveId } = require('../validation');
function adminController(reportService, users) {
  return {
    report: async (req, res, next) => {
      try { res.json(await reportService.execute()); } catch (error) { next(error); }
    },
    deleteUser: async (req, res, next) => {
      try {
        await users.delete(positiveId(req.params.id));
        res.send('Usuário deletado');
      } catch (error) { next(error); }
    },
  };
}
module.exports = { adminController };
