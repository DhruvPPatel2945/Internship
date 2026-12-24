require('dotenv').config();
module.exports = {
  port: process.env.PORT || 4000,
  jwtSecret: process.env.JWT_SECRET || 'dev-secret-change-me',
  jwtExpiresIn: process.env.JWT_EXPIRES_IN || '7d',
  redisUrl: process.env.REDIS_URL || 'redis://localhost:6379',
  providerMode: process.env.PROVIDER_MODE || 'mock',
  maxAttempts: Number(process.env.MAX_ATTEMPTS || 5),
  backoffDelayMs: Number(process.env.BACKOFF_DELAY_MS || 3000),
  ratePerMin: {
    EMAIL: Number(process.env.EMAIL_RATE_PER_MIN || 100),
    SMS: Number(process.env.SMS_RATE_PER_MIN || 30),
    WHATSAPP: Number(process.env.WHATSAPP_RATE_PER_MIN || 50)
  }
};
