const nodemailer = require('nodemailer');
const env = require('../config/env');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
async function send(notification) {
  if (env.providerMode === 'real' && notification.channel === 'EMAIL' && process.env.SMTP_HOST) {
    const transporter = nodemailer.createTransport({ host: process.env.SMTP_HOST, port: Number(process.env.SMTP_PORT || 587), auth: { user: process.env.SMTP_USER, pass: process.env.SMTP_PASS } });
    const info = await transporter.sendMail({ from: process.env.SMTP_FROM, to: notification.destination, subject: notification.renderedSubject, text: notification.renderedBody });
    return { providerMessageId: info.messageId, provider: 'smtp' };
  }
  // Mock provider: perfect for demo / screen recording.
  // Destination ending 0000 or containing "fail", or payload.forceFail=true, always fails -> shows retry + DLQ.
  await sleep(200);
  if (notification.payload?.forceFail || notification.destination.includes('fail') || notification.destination.endsWith('0000')) {
    throw new Error(notification.channel + ' provider rejected destination ' + notification.destination);
  }
  return { providerMessageId: notification.channel.toLowerCase() + '_' + Date.now(), provider: 'mock-' + notification.channel.toLowerCase() };
}
module.exports = { send };
