const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'markdown.js'), 'utf8');
const context = {window: {}};
vm.createContext(context);
vm.runInContext(source, context);

const markdown = [
  '## Расписание занятий',
  '',
  '| Пара | Время | Ауд. | Вид |',
  '|---:|---|---:|---|',
  '| 4 | 14:25–15:45 | 1435 | лекция |',
  '| 5 | 16:05–17:25 | 1435 | практика |',
].join('\n');
const html = context.window.RagMarkdown.render(markdown);
assert.match(html, /<table class="markdown-table">/);
assert.match(html, /<th style="text-align:right">Пара<\/th>/);
assert.match(html, /<td style="text-align:left">14:25–15:45<\/td>/);
assert.doesNotMatch(html, /\| Пара \|/);

const escapedLeadingPipe = ['\\| Пара | Время |', '|---|---|', '| 1 | 09:00 |'].join('\n');
assert.match(context.window.RagMarkdown.render(escapedLeadingPipe), /<table/);

const unsafe = context.window.RagMarkdown.render('<img src=x onerror=alert(1)>');
assert.doesNotMatch(unsafe, /<img/);
assert.match(unsafe, /&lt;img/);

console.log('Markdown renderer tests passed');
