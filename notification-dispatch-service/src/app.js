const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const morgan = require('morgan');
const swaggerUi = require('swagger-ui-express');
const YAML = require('yamljs');
const path = require('path');
const requestId = require('./middleware/requestId');
const errorHandler = require('./middleware/errorHandler');
const prisma = require('./config/prisma');

const app = express();
app.use(helmet());
app.use(cors());
app.use(express.json({ limit: '1mb' }));
app.use(morgan('dev'));
app.use(requestId);

app.get('/health', async (req, res) => {
  try {
    await prisma.$queryRaw`SELECT 1`;
    res.json({ success: true, data: { status: 'ok', db: 'ok', time: new Date().toISOString() }, requestId: req.requestId });
  } catch (e) {
    res.status(503).json({ success: false, error: { code: 'DB_DOWN', message: 'Database not reachable' }, requestId: req.requestId });
  }
});

try {
  const doc = YAML.load(path.join(__dirname, 'docs', 'openapi.yaml'));
  app.use('/api-docs', swaggerUi.serve, swaggerUi.setup(doc));
} catch (e) {
  console.warn('Swagger load failed', e.message);
}

app.use('/api/v1/auth', require('./routes/authRoutes'));
app.use('/api/v1/templates', require('./routes/templateRoutes'));
app.use('/api/v1/recipients', require('./routes/recipientRoutes'));
app.use('/api/v1/notifications', require('./routes/notificationRoutes'));
app.use('/api/v1/status', require('./routes/statusRoutes'));
app.use('/api/v1/dead-letter', require('./routes/deadLetterRoutes'));

app.use((req, res) => res.status(404).json({ success: false, error: { code: 'ROUTE_NOT_FOUND', message: 'Route not found' }, requestId: req.requestId }));
app.use(errorHandler);

module.exports = app;
