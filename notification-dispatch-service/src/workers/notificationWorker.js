const { Worker } = require('bullmq');
const connection = require('../config/redis');
const prisma = require('../config/prisma');
const provider = require('../providers');

function startWorker(channel, queueName) {
  const worker = new Worker(
    queueName,
    async (job) => {
      const notification = await prisma.notification.findUnique({ where: { id: job.data.notificationId } });
      if (!notification || notification.status === 'CANCELLED' || notification.status === 'SENT') return;
      const attemptNumber = job.attemptsMade + 1;
      await prisma.notification.update({
        where: { id: notification.id },
        data: { status: 'PROCESSING', attempts: attemptNumber }
      });
      try {
        const result = await provider.send(notification);
        await prisma.notificationAttempt.create({
          data: { notificationId: notification.id, attemptNumber, status: 'SUCCESS', providerResponse: result }
        });
        await prisma.notification.update({
          where: { id: notification.id },
          data: { status: 'SENT', sentAt: new Date(), providerMessageId: result.providerMessageId, lastError: null }
        });
        console.log(channel, 'sent', notification.id);
      } catch (err) {
        await prisma.notificationAttempt.create({
          data: { notificationId: notification.id, attemptNumber, status: 'FAILED', error: err.message }
        });
        await prisma.notification.update({
          where: { id: notification.id },
          data: { status: 'FAILED', lastError: err.message }
        });
        throw err;
      }
    },
    {
      connection,
      concurrency: 20
    }
  );

  worker.on('failed', (job, err) => {
    if (!job) return;
    console.log(channel, 'job failed', job.id, 'attempt', job.attemptsMade, err.message);
  });

  return worker;
}

const workers = [
  startWorker('EMAIL', 'notifications-email'),
  startWorker('SMS', 'notifications-sms'),
  startWorker('WHATSAPP', 'notifications-whatsapp')
];
console.log('Workers started for EMAIL, SMS, WHATSAPP queues');
process.on('SIGTERM', async () => {
  await Promise.all(workers.map(w => w.close()));
  process.exit(0);
});
