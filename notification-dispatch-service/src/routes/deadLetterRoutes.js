const router = require('express').Router();
const prisma = require('../config/prisma');
const auth = require('../middleware/auth');
const { ok } = require('../utils/response');
const { parsePagination, pageMeta } = require('../utils/pagination');
const { enqueue } = require('../services/queueService');
const { ApiError } = require('../utils/errors');
router.use(auth);
router.get('/', async (req,res,next)=>{ try{ const {page,limit,skip}=parsePagination(req.query); const [total,items]=await Promise.all([prisma.deadLetter.count(),prisma.deadLetter.findMany({skip,take:limit,orderBy:{movedAt:'desc'},include:{notification:true}})]); ok(res,items,200,pageMeta(total,page,limit)); }catch(e){next(e);} });
router.post('/:id/retry', async (req,res,next)=>{
  try{
    const dl = await prisma.deadLetter.findUnique({ where:{id:req.params.id}, include:{notification:true} });
    if(!dl) throw new ApiError(404,'NOT_FOUND','Dead letter not found');
    // Optional fix: { destination: "+91...", payload: {...} } before retry
    const data={ status:'QUEUED', attempts:0, lastError:null };
    if(req.body?.destination) data.destination=req.body.destination;
    const notification = await prisma.notification.update({ where:{id:dl.notificationId}, data });
    await prisma.deadLetter.update({ where:{id:dl.id}, data:{retriedAt:new Date()} });
    // Remove old failed job id conflict by using a fresh enqueue via queue directly
    const { queues } = require('../services/queueService');
    const env = require('../config/env');
    await queues[notification.channel].add('send',{notificationId:notification.id},{ attempts:env.maxAttempts, backoff:{type:'exponential',delay:env.backoffDelayMs}, priority:notification.priority });
    ok(res,{ message:'Re-queued from dead letter', notification },202);
  }catch(e){next(e);}
});
router.delete('/:id', async (req,res,next)=>{ try{ await prisma.deadLetter.delete({where:{id:req.params.id}}); ok(res,{deleted:true}); }catch(e){next(e);} });
module.exports = router;
