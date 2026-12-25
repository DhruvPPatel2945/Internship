const router = require('express').Router();
const { z } = require('zod');
const prisma = require('../config/prisma');
const auth = require('../middleware/auth');
const validate = require('../middleware/validate');
const { ok } = require('../utils/response');
const { parsePagination, pageMeta } = require('../utils/pagination');
const { createOne } = require('../services/notificationService');
const { ApiError } = require('../utils/errors');
router.use(auth);
const single = z.object({
  templateId: z.string().uuid(), channel: z.enum(['EMAIL','SMS','WHATSAPP']),
  recipientId: z.string().uuid().optional(), destination: z.string().min(3).optional(),
  payload: z.record(z.any()).default({}), priority: z.enum(['HIGH','NORMAL','LOW']).default('NORMAL'),
  scheduledAt: z.string().datetime().optional(), idempotencyKey: z.string().min(8).optional()
}).refine(d => d.recipientId || d.destination, { message: 'recipientId or destination is required' });

router.post('/', validate(single), async (req,res,next)=>{ try{ const r=await createOne(req.body); ok(res,r.notification,r.duplicate?200:202); }catch(e){next(e);} });

router.post('/bulk', validate(z.object({
  templateId: z.string().uuid(), channel: z.enum(['EMAIL','SMS','WHATSAPP']),
  batchId: z.string().uuid().optional(), recipientIds: z.array(z.string().uuid()).max(1000).optional(),
  payload: z.record(z.any()).default({}), priority: z.enum(['HIGH','NORMAL','LOW']).default('NORMAL'),
  scheduledAt: z.string().datetime().optional()
}).refine(d=>d.batchId||d.recipientIds?.length,{message:'batchId or recipientIds required'})), async (req,res,next)=>{
  try{
    let ids = req.body.recipientIds || [];
    if (req.body.batchId) ids = (await prisma.recipient.findMany({ where:{batchId:req.body.batchId}, select:{id:true}, take:1000 })).map(r=>r.id);
    const results=[]; const failures=[];
    for (const recipientId of ids) {
      try { const r=await createOne({ templateId:req.body.templateId, channel:req.body.channel, recipientId, payload:req.body.payload, priority:req.body.priority, scheduledAt:req.body.scheduledAt }); results.push(r.notification.id); }
      catch(e){ failures.push({ recipientId, error:e.message }); }
    }
    ok(res,{ queued:results.length, failed:failures.length, notificationIds:results, failures },202);
  }catch(e){next(e);}
});

router.get('/', async (req,res,next)=>{ try{ const {page,limit,skip}=parsePagination(req.query); const where={}; if(req.query.status) where.status=req.query.status; if(req.query.channel) where.channel=req.query.channel; if(req.query.recipientId) where.recipientId=req.query.recipientId; const [total,items]=await Promise.all([prisma.notification.count({where}),prisma.notification.findMany({where,skip,take:limit,orderBy:{createdAt:'desc'},include:{template:{select:{name:true}},recipient:{select:{name:true}}}})]); ok(res,items,200,pageMeta(total,page,limit)); }catch(e){next(e);} });
router.get('/:id', async (req,res,next)=>{ try{ const n=await prisma.notification.findUnique({where:{id:req.params.id},include:{template:true,recipient:true,attemptLogs:{orderBy:{attemptedAt:'asc'}}}}); if(!n) throw new ApiError(404,'NOT_FOUND','Notification not found'); ok(res,n);}catch(e){next(e);} });
router.get('/:id/status', async (req,res,next)=>{ try{ const n=await prisma.notification.findUnique({where:{id:req.params.id},select:{id:true,status:true,channel:true,destination:true,attempts:true,maxAttempts:true,lastError:true,providerMessageId:true,sentAt:true,createdAt:true}}); if(!n) throw new ApiError(404,'NOT_FOUND','Notification not found'); ok(res,n);}catch(e){next(e);} });
router.get('/:id/attempts', async (req,res,next)=>{ try{ ok(res, await prisma.notificationAttempt.findMany({where:{notificationId:req.params.id},orderBy:{attemptedAt:'asc'}})); }catch(e){next(e);} });
router.post('/:id/cancel', async (req,res,next)=>{ try{ const n=await prisma.notification.findUnique({where:{id:req.params.id}}); if(!n) throw new ApiError(404,'NOT_FOUND','Notification not found'); if(!['QUEUED','FAILED'].includes(n.status)) throw new ApiError(409,'CANNOT_CANCEL','Only QUEUED or FAILED can be cancelled'); ok(res, await prisma.notification.update({where:{id:n.id},data:{status:'CANCELLED'}})); }catch(e){next(e);} });
module.exports = router;
