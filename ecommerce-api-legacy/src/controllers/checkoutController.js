function checkoutController(service) {
  return async (req, res, next) => {
    try { res.status(200).json(await service.execute(req.body)); } catch (error) { next(error); }
  };
}
module.exports = { checkoutController };
