module.exports = (err, req, res, next) => {
  console.error(err);
  const status = err.status || (err.code === 'P2002' ? 409 : err.code === 'P2025' ? 404 : 500);
  const code = err.code && err.status ? err.code : status === 409 ? 'CONFLICT' : status === 404 ? 'NOT_FOUND' : 'INTERNAL_ERROR';
  res.status(status).json({ success: false, error: { code, message: status === 500 ? 'Internal server error' : err.message, details: err.details || undefined }, requestId: req.requestId });
};
