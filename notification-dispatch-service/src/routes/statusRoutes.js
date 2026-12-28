const router = require('express').Router();
const prisma = require('../config/prisma');
const auth = require('../middleware/auth');
const { queues } = require('../services/queueService');
const env = require('../config/env');
const { ok } = require('../utils/response');
router.get('/queues', auth, async (req,res,next)=>{
  try{
    const data={};
    for (const [channel,q] of Object.entries(queues)) {
      const counts = await q.getJobCounts('waiting','active','completed','failed','delayed');
      data[channel]={ queue:q.name, ratePerMin:env.ratePerMin[channel], counts };
    }
    const byStatus = await prisma.notification.groupBy({ by:['status'], _count:true });
    ok(res,{ queues:data, notificationsByStatus:byStatus, maxAttempts:env.maxAttempts, backoff:'exponential '+env.backoffDelayMs+'ms' });
  }catch(e){next(e);}
});
module.exports = router;
