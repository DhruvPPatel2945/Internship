const { ApiError } = require('../utils/errors');
module.exports = (schema) => (req, res, next) => {
  const result = schema.safeParse(req.body);
  if (!result.success) return next(new ApiError(422, 'VALIDATION_ERROR', 'Validation failed', result.error.flatten()));
  req.body = result.data; next();
};
