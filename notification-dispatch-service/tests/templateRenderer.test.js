const test = require('node:test');
const assert = require('node:assert');
const { render } = require('../src/utils/templateRenderer');
test('renders variables', () => {
  assert.strictEqual(render('Hello {{name}}, score {{score}}', { name: 'Aarav', score: 180 }).output, 'Hello Aarav, score 180');
});
test('reports missing variables', () => {
  assert.deepStrictEqual(render('Hello {{name}} {{x}}', { name: 'A' }).missing, ['x']);
});
