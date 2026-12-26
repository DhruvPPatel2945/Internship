const { Queue } = require('bullmq');
const connection = require('../config/redis');

const queues = {
  EMAIL: new Queue('notifications-email', { connection }),
  SMS: new Queue('notifications-sms', { connection }),
  WHATSAPP: new Queue('notifications-whatsapp', { connection })
};

async function enqueue(notification) {
  const delay = notification.scheduledAt
    ? Math.max(0, new Date(notification.scheduledAt).getTime() - Date.now())
    : 0;
  return queues[notification.channel].add(
    'send',
    { notificationId: notification.id },
    {
      jobId: notification.id,
      delay,
      priority: notification.priority,
      removeOnComplete: 1000,
      removeOnFail: false
    }
  );
}

module.exports = { queues, enqueue };
