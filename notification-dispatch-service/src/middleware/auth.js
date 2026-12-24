const jwt = require('jsonwebtoken');
const crypto = require('crypto');
const env = require('../config/env');
const prisma = require('../config/prisma');
const { ApiError } = require('../utils/errors');
module.exports = async (req, res, next) => {
  try {
    const apiKey = req.headers['x-api-key'];
    if (apiKey) {
      const keyHash = crypto.createHash('sha256').update(apiKey).digest('hex');
      const found = await prisma.apiKey.findFirst({ where: { keyHash, isActive: true }, include: { user: true } });
      if (!found) throw new ApiError(401, 'UNAUTHORIZED', 'Invalid API key');
      req.user = found.user; return next();
    }
    const header = req.headers.authorization || '';
    if (!header.startsWith('Bearer ')) throw new ApiError(401, 'UNAUTHORIZED', 'Missing Bearer token or x-api-key');
    req.user = jwt.verify(header.slice(7), env.jwtSecret);
    next();
  } catch (e) { next(e.status ? e : new ApiError(401, 'UNAUTHORIZED', 'Invalid or expired token')); }
};
