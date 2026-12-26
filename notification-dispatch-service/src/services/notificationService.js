const prisma = require('../config/prisma');
const { ApiError } = require('../utils/errors');
const { render } = require('../utils/templateRenderer');
const { enqueue } = require('./queueService');
const env = require('../config/env');

function destinationFor(channel, recipient, direct) {
  if (direct) return direct;
  if (!recipient) return null;
  if (channel === 'EMAIL') return recipient.email;
  if (channel === 'SMS') return recipient.phone;
  return recipient.whatsappNumber || recipient.phone;
}

async function createOne(input) {
  if (input.idempotencyKey) {
    const existing = await prisma.notification.findUnique({ where: { idempotencyKey: input.idempotencyKey } });
    if (existing) return { notification: existing, duplicate: true };
  }
  const template = await prisma.template.findUnique({ where: { id: input.templateId } });
  if (!template || !template.isActive) throw new ApiError(404, 'TEMPLATE_NOT_FOUND', 'Active template not found');
  if (template.channel !== input.channel) throw new ApiError(422, 'CHANNEL_MISMATCH', 'Template channel does not match notification channel');
  let recipient = null;
  if (input.recipientId) {
    recipient = await prisma.recipient.findUnique({ where: { id: input.recipientId } });
    if (!recipient) throw new ApiError(404, 'RECIPIENT_NOT_FOUND', 'Recipient not found');
  }
  const destination = destinationFor(input.channel, recipient, input.destination);
  if (!destination) throw new ApiError(422, 'DESTINATION_MISSING', 'No destination for channel ' + input.channel);
  const payload = { name: recipient?.name, ...(input.payload || {}) };
  const body = render(template.body, payload);
  const subject = template.subject ? render(template.subject, payload) : { output: null, missing: [] };
  const missing = [...body.missing, ...subject.missing];
  if (missing.length) throw new ApiError(422, 'MISSING_VARIABLES', 'Missing template variables', { missing });
  const priorityMap = { HIGH: 1, NORMAL: 5, LOW: 10 };
  const notification = await prisma.notification.create({
    data: {
      templateId: template.id,
      recipientId: recipient?.id || null,
      channel: input.channel,
      destination,
      payload,
      renderedSubject: subject.output,
      renderedBody: body.output,
      priority: priorityMap[input.priority || 'NORMAL'],
      scheduledAt: input.scheduledAt ? new Date(input.scheduledAt) : null,
      maxAttempts: env.maxAttempts,
      idempotencyKey: input.idempotencyKey || null
    }
  });
  await enqueue(notification);
  return { notification, duplicate: false };
}

module.exports = { createOne };
