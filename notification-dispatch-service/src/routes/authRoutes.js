const router = require('express').Router();
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const crypto = require('crypto');
const { z } = require('zod');
const prisma = require('../config/prisma');
const env = require('../config/env');
const validate = require('../middleware/validate');
const auth = require('../middleware/auth');
const { ok } = require('../utils/response');
const { ApiError } = require('../utils/errors');

router.post('/register', validate(z.object({ name: z.string().min(2), email: z.string().email(), password: z.string().min(8) })), async (req, res, next) => {
  try {
    const user = await prisma.user.create({ data: { name: req.body.name, email: req.body.email, passwordHash: await bcrypt.hash(req.body.password, 10) } });
    ok(res, { id: user.id, name: user.name, email: user.email, role: user.role }, 201);
  } catch (e) { next(e); }
});
router.post('/login', validate(z.object({ email: z.string().email(), password: z.string().min(1) })), async (req, res, next) => {
  try {
    const user = await prisma.user.findUnique({ where: { email: req.body.email } });
    if (!user || !(await bcrypt.compare(req.body.password, user.passwordHash))) throw new ApiError(401, 'INVALID_CREDENTIALS', 'Invalid email or password');
    const token = jwt.sign({ id: user.id, email: user.email, role: user.role }, env.jwtSecret, { expiresIn: env.jwtExpiresIn });
    ok(res, { token, user: { id: user.id, name: user.name, email: user.email, role: user.role } });
  } catch (e) { next(e); }
});
router.post('/api-keys', auth, validate(z.object({ name: z.string().min(2) })), async (req, res, next) => {
  try {
    const plain = 'nds_' + crypto.randomBytes(24).toString('hex');
    const keyHash = crypto.createHash('sha256').update(plain).digest('hex');
    const saved = await prisma.apiKey.create({ data: { name: req.body.name, keyHash, userId: req.user.id } });
    ok(res, { id: saved.id, name: saved.name, apiKey: plain, note: 'Copy now, shown only once' }, 201);
  } catch (e) { next(e); }
});
module.exports = router;
