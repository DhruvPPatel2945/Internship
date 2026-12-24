exports.parsePagination = (query) => {
  const page = Math.max(1, Number(query.page || 1));
  const limit = Math.min(100, Math.max(1, Number(query.limit || 20)));
  return { page, limit, skip: (page - 1) * limit };
};
exports.pageMeta = (total, page, limit) => ({ total, page, limit, totalPages: Math.ceil(total / limit) || 1 });
