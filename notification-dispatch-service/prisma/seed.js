const { PrismaClient } = require('@prisma/client');
const bcrypt = require('bcryptjs');
const prisma = new PrismaClient();
async function main() {
  const passwordHash = await bcrypt.hash('Admin@123', 10);
  const admin = await prisma.user.upsert({
    where: { email: 'admin@institute.example' },
    update: {},
    create: { name: 'Institute Admin', email: 'admin@institute.example', passwordHash, role: 'ADMIN' }
  });
  const batch = await prisma.batch.create({ data: { name: 'JEE 2027 Morning', examType: 'JEE' } });
  const students = await Promise.all([
    prisma.recipient.create({ data: { name: 'Aarav Patel', email: 'aarav@example.com', phone: '+919876543210', whatsappNumber: '+919876543210', batchId: batch.id } }),
    prisma.recipient.create({ data: { name: 'Priya Shah', email: 'priya@example.com', phone: '+919876543211', whatsappNumber: '+919876543211', batchId: batch.id } }),
    prisma.recipient.create({ data: { name: 'Fail Demo', email: 'fail@example.com', phone: '+919999990000', whatsappNumber: '+919999990000', batchId: batch.id } })
  ]);
  const templates = [
    { name: 'fee_reminder', channel: 'EMAIL', subject: 'Fee reminder for {{course}}', body: 'Hello {{name}}, your fee of Rs.{{amount}} for {{course}} is due on {{dueDate}}.', variables: ['name','amount','course','dueDate'] },
    { name: 'class_schedule', channel: 'WHATSAPP', body: 'Hello {{name}}, your {{subject}} class is at {{time}} on {{date}}. Join: {{link}}', variables: ['name','subject','time','date','link'] },
    { name: 'result_alert', channel: 'SMS', body: 'Hello {{name}}, your {{exam}} result is out. Score: {{score}}. Check portal.', variables: ['name','exam','score'] }
  ];
  for (const t of templates) {
    await prisma.template.upsert({ where: { name_channel: { name: t.name, channel: t.channel } }, update: t, create: { ...t, createdById: admin.id } });
  }
  console.log('Seed done');
  console.log('Admin: admin@institute.example / Admin@123');
  console.log('Batch:', batch.id);
  console.log('Students:', students.map(s => s.id));
}
main().finally(() => prisma.$disconnect());
