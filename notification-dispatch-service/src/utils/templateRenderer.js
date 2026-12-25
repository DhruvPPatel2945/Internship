function render(template, data = {}) {
  const missing = [];
  const output = String(template || '').replace(/\{\{\s*(\w+)\s*\}\}/g, (_, key) => {
    if (data[key] === undefined || data[key] === null) { missing.push(key); return ''; }
    return String(data[key]);
  });
  return { output, missing: [...new Set(missing)] };
}
module.exports = { render };
