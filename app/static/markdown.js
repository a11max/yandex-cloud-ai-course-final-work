(() => {
  "use strict";

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[ch]));
  }

  function inlineMarkdown(value) {
    let safe = escapeHtml(value);
    safe = safe.replace(/`([^`]+)`/g, '<code>$1</code>');
    safe = safe.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    safe = safe.replace(/~~([^~]+)~~/g, '<del>$1</del>');
    safe = safe.replace(/\*([^*]+)\*/g, '<em>$1</em>');
    safe = safe.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    return safe;
  }

  function normalizeTableBoundary(line) {
    // Some model outputs escape only the first/last pipe; these are table borders,
    // not literal pipe characters inside a cell.
    return String(line).trim().replace(/^\\\|/, '|').replace(/\\\|$/, '|');
  }

  function splitTableCells(line) {
    let value = normalizeTableBoundary(line);
    if (value.startsWith('|')) value = value.slice(1);
    if (value.endsWith('|')) value = value.slice(0, -1);
    const cells = [];
    let cell = '';
    for (let i = 0; i < value.length; i += 1) {
      const ch = value[i];
      if (ch === '\\' && value[i + 1] === '|') {
        cell += '|';
        i += 1;
      } else if (ch === '|') {
        cells.push(cell.trim());
        cell = '';
      } else {
        cell += ch;
      }
    }
    cells.push(cell.trim());
    return cells;
  }

  function isTableSeparator(line) {
    if (!String(line).includes('|')) return false;
    const cells = splitTableCells(line);
    return cells.length >= 2 && cells.every((cell) => /^:?-{3,}:?$/.test(cell.replace(/\s/g, '')));
  }

  function isTableStart(lines, index) {
    return index + 1 < lines.length && String(lines[index]).includes('|') && isTableSeparator(lines[index + 1]);
  }

  function renderTable(lines, startIndex) {
    const headers = splitTableCells(lines[startIndex]);
    const separators = splitTableCells(lines[startIndex + 1]);
    const aligns = headers.map((_, index) => {
      const marker = (separators[index] || '---').replace(/\s/g, '');
      if (marker.startsWith(':') && marker.endsWith(':')) return 'center';
      if (marker.endsWith(':')) return 'right';
      return 'left';
    });
    const rows = [];
    let index = startIndex + 2;
    while (index < lines.length && String(lines[index]).trim() && String(lines[index]).includes('|')) {
      const cells = splitTableCells(lines[index]);
      if (cells.length === 1 && !String(lines[index]).trim().startsWith('|')) break;
      rows.push(cells);
      index += 1;
    }
    const cellHtml = (cells, tag) => {
      const normalized = headers.map((_, col) => cells[col] ?? '');
      return `<tr>${normalized.map((cell, col) => `<${tag} style="text-align:${aligns[col]}">${inlineMarkdown(cell)}</${tag}>`).join('')}</tr>`;
    };
    const html = `<div class="table-wrap"><table class="markdown-table"><thead>${cellHtml(headers, 'th')}</thead><tbody>${rows.map((row) => cellHtml(row, 'td')).join('')}</tbody></table></div>`;
    return {html, nextIndex: index};
  }

  function render(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n');
    const out = [];
    let paragraph = [];
    let listType = null;
    let code = false;
    let codeLines = [];
    const flushParagraph = () => {
      if (paragraph.length) {
        out.push(`<p>${inlineMarkdown(paragraph.join(' '))}</p>`);
        paragraph = [];
      }
    };
    const closeList = () => {
      if (listType) { out.push(`</${listType}>`); listType = null; }
    };

    for (let i = 0; i < lines.length; i += 1) {
      const line = lines[i];
      const trimmed = line.trim();
      if (trimmed.startsWith('```')) {
        flushParagraph(); closeList();
        if (!code) { code = true; codeLines = []; }
        else { out.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`); code = false; }
        continue;
      }
      if (code) { codeLines.push(line); continue; }
      if (!trimmed) { flushParagraph(); closeList(); continue; }

      if (isTableStart(lines, i)) {
        flushParagraph(); closeList();
        const table = renderTable(lines, i);
        out.push(table.html);
        i = table.nextIndex - 1;
        continue;
      }

      const heading = trimmed.match(/^(#{1,6})\s+(.+)$/);
      if (heading) {
        flushParagraph(); closeList();
        const level = Math.min(heading[1].length, 4);
        out.push(`<h${level}>${inlineMarkdown(heading[2])}</h${level}>`);
        continue;
      }
      if (/^([-*_])\1\1+$/.test(trimmed)) { flushParagraph(); closeList(); out.push('<hr>'); continue; }
      const quote = trimmed.match(/^>\s?(.*)$/);
      if (quote) { flushParagraph(); closeList(); out.push(`<blockquote>${inlineMarkdown(quote[1])}</blockquote>`); continue; }
      const bullet = line.match(/^\s*[-*+]\s+(.+)$/);
      const numbered = line.match(/^\s*\d+[.)]\s+(.+)$/);
      if (bullet || numbered) {
        flushParagraph();
        const desired = bullet ? 'ul' : 'ol';
        if (listType !== desired) { closeList(); out.push(`<${desired}>`); listType = desired; }
        out.push(`<li>${inlineMarkdown((bullet || numbered)[1])}</li>`);
        continue;
      }
      closeList();
      paragraph.push(trimmed);
    }
    if (code) out.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`);
    flushParagraph(); closeList();
    return out.join('');
  }

  window.RagMarkdown = {render};
})();
