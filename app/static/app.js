(() => {
  let csrfToken = '';
  let currentConversationId = null;
  let currentUser = null;
  let busy = false;
  let toastTimer = null;

  const APP_BASE_URL = document.querySelector('base')?.href || new URL('/', window.location.href).href;
  const appUrl = (path) => new URL(String(path).replace(/^\/+/, ''), APP_BASE_URL).toString();
  const $ = (id) => document.getElementById(id);
  const messagesBox = $('messages');
  const welcome = $('welcome');
  const input = $('message-input');

  function showToast(message) {
    const toast = $('toast');
    toast.textContent = message;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 4200);
  }

  async function api(url, options = {}) {
    const headers = new Headers(options.headers || {});
    if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes((options.method || 'GET').toUpperCase()) && csrfToken) {
      headers.set('X-CSRF-Token', csrfToken);
    }
    const response = await fetch(appUrl(url), {...options, headers, credentials: 'same-origin'});
    let data = {};
    try { data = await response.json(); } catch (_) { /* empty body */ }
    if (response.status === 401) {
      window.location.assign(appUrl('login'));
      throw new Error('Сессия завершена. Войдите снова.');
    }
    if (!response.ok) throw new Error(data.detail || 'Ошибка запроса');
    return data;
  }


  function setBusy(value) {
    busy = value;
    $('send-button').disabled = value;
    input.disabled = value;
    $('send-button').textContent = value ? '…' : '↑';
  }

  function appendSources(body, sources = []) {
    if (!sources || !sources.length) return;
    const sourceWrap = document.createElement('div');
    sourceWrap.className = 'sources';
    const title = document.createElement('div');
    title.className = 'sources-title';
    title.textContent = 'Источники';
    sourceWrap.append(title);
    sources.forEach((source) => {
      const label = source.filename || source.title || 'Источник';
      if (source.url && /^https?:\/\//i.test(source.url)) {
        const link = document.createElement('a');
        link.className = 'source-chip';
        link.textContent = label;
        link.href = source.url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        sourceWrap.append(link);
      } else {
        const chip = document.createElement('span');
        chip.className = 'source-chip';
        chip.textContent = label;
        sourceWrap.append(chip);
      }
    });
    body.append(sourceWrap);
  }

  function renderMessage(role, content, sources = []) {
    const row = document.createElement('article');
    row.className = `message ${role}`;
    const avatar = document.createElement('div');
    avatar.className = 'message-avatar';
    avatar.textContent = role === 'user' ? (currentUser?.display_name?.slice(0, 1) || 'П') : 'МА';
    const body = document.createElement('div');
    body.className = 'message-body';
    const roleLabel = document.createElement('div');
    roleLabel.className = 'message-role';
    roleLabel.textContent = role === 'user' ? 'Вы' : 'Максименко А.Н.';
    const contentNode = document.createElement('div');
    contentNode.className = 'message-content';
    contentNode.innerHTML = window.RagMarkdown.render(content);
    body.append(roleLabel, contentNode);
    appendSources(body, sources);
    row.append(avatar, body);
    messagesBox.append(row);
    welcome.hidden = true;
    $('chat-scroll').scrollTop = $('chat-scroll').scrollHeight;
    return row;
  }

  function renderTyping() {
    const row = document.createElement('article');
    row.className = 'message assistant';
    row.id = 'typing-indicator';
    const avatar = document.createElement('div');
    avatar.className = 'message-avatar';
    avatar.textContent = 'МА';
    const body = document.createElement('div');
    body.className = 'message-body';
    const roleLabel = document.createElement('div');
    roleLabel.className = 'message-role';
    roleLabel.textContent = 'Максименко А.Н.';
    const activity = document.createElement('div');
    activity.className = 'agent-activity';
    const pulse = document.createElement('span');
    pulse.className = 'agent-activity-pulse';
    const status = document.createElement('span');
    status.className = 'agent-activity-text';
    status.textContent = 'Анализирую запрос';
    activity.append(pulse, status);
    const content = document.createElement('div');
    content.className = 'message-content streaming-content';
    body.append(roleLabel, activity, content);
    row.append(avatar, body);
    messagesBox.append(row);
    welcome.hidden = true;
    $('chat-scroll').scrollTop = $('chat-scroll').scrollHeight;
    return {row, body, activity, status, content, answer: ''};
  }

  function updateStreamStatus(stream, text) {
    if (!stream || !text) return;
    stream.status.textContent = text;
    stream.activity.classList.remove('status-settled');
    $('chat-scroll').scrollTop = $('chat-scroll').scrollHeight;
  }

  function finalizeStream(stream, answer, sources = []) {
    if (!stream) return;
    stream.activity.classList.add('status-settled');
    stream.activity.querySelector('.agent-activity-pulse')?.classList.add('done');
    stream.status.textContent = 'Готово';
    stream.content.classList.remove('streaming-content');
    stream.content.innerHTML = window.RagMarkdown.render(answer || stream.answer || 'Модель не вернула текстовый ответ.');
    appendSources(stream.body, sources);
    $('chat-scroll').scrollTop = $('chat-scroll').scrollHeight;
  }


  function updateQuota(usage) {
    if (!usage) return;
    const daily = usage.daily || {used:0, limit:30};
    const monthly = usage.monthly || {used:0, limit:500};
    const tokens = usage.tokens || {used:0, limit:null};
    $('daily-value').textContent = `${daily.used} / ${daily.limit}`;
    $('monthly-value').textContent = `${monthly.used} / ${monthly.limit}`;
    $('daily-bar').style.width = `${Math.min(100, daily.used / Math.max(1,daily.limit) * 100)}%`;
    $('monthly-bar').style.width = `${Math.min(100, monthly.used / Math.max(1,monthly.limit) * 100)}%`;
    const tokenText = `Токены за месяц: ${Number(tokens.used || 0).toLocaleString('ru-RU')}`;
    $('token-summary').textContent = tokens.limit ? `${tokenText} / ${Number(tokens.limit).toLocaleString('ru-RU')}` : tokenText;
  }

  async function deleteConversation(id, title) {
    if (busy) {
      showToast('Дождитесь завершения текущего запроса, прежде чем удалять диалог.');
      return;
    }
    const label = title || 'Новый диалог';
    if (!window.confirm(`Удалить диалог «${label}» вместе со всеми его сообщениями? Это действие нельзя отменить.`)) return;
    try {
      await api(`/api/conversations/${encodeURIComponent(id)}`, {method: 'DELETE'});
      if (currentConversationId === id) {
        currentConversationId = null;
        $('current-title').textContent = 'Новый диалог';
        messagesBox.replaceChildren();
        welcome.hidden = false;
      }
      await loadConversationList();
      showToast('Диалог удалён');
    } catch (error) {
      showToast(error.message);
    }
  }

  async function loadConversationList() {
    const data = await api('/api/conversations');
    const list = $('conversation-list');
    list.replaceChildren();
    data.items.forEach((item) => {
      const row = document.createElement('div');
      row.className = 'conversation-row';
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'conversation-item' + (item.id === currentConversationId ? ' active' : '');
      button.textContent = item.title || 'Новый диалог';
      button.title = item.title || 'Новый диалог';
      button.addEventListener('click', () => openConversation(item.id, item.title));
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'conversation-delete';
      remove.textContent = '×';
      remove.title = 'Удалить диалог';
      remove.setAttribute('aria-label', `Удалить диалог: ${item.title || 'Новый диалог'}`);
      remove.addEventListener('click', (event) => {
        event.stopPropagation();
        deleteConversation(item.id, item.title);
      });
      row.append(button, remove);
      list.append(row);
    });
  }

  async function openConversation(id, title) {
    try {
      const data = await api(`/api/conversations/${encodeURIComponent(id)}/messages`);
      currentConversationId = id;
      $('current-title').textContent = title || 'Диалог';
      messagesBox.replaceChildren();
      welcome.hidden = data.items.length > 0;
      data.items.forEach((message) => renderMessage(message.role, message.content, message.sources));
      await loadConversationList();
    } catch (error) { showToast(error.message); }
  }

  async function createConversation() {
    const data = await api('/api/conversations', {method:'POST', body:JSON.stringify({title:'Новый диалог'})});
    currentConversationId = data.id;
    $('current-title').textContent = 'Новый диалог';
    messagesBox.replaceChildren();
    welcome.hidden = false;
    await loadConversationList();
  }

  async function sendMessage(text) {
    const question = (text || '').trim();
    if (!question || busy) return;
    setBusy(true);
    renderMessage('user', question);
    input.value = '';
    input.style.height = '30px';
    const stream = renderTyping();
    try {
      const headers = new Headers({'Content-Type': 'application/json'});
      if (csrfToken) headers.set('X-CSRF-Token', csrfToken);
      const response = await fetch(appUrl('/api/chat'), {
        method: 'POST',
        headers,
        credentials: 'same-origin',
        body: JSON.stringify({message: question, conversation_id: currentConversationId})
      });
      if (response.status === 401) {
        window.location.assign(appUrl('login'));
        throw new Error('Сессия завершена. Войдите снова.');
      }
      if (!response.ok) {
        let errorData = {};
        try { errorData = await response.json(); } catch (_) { /* proxy error may be plain text */ }
        throw new Error(errorData.detail || errorData.message || `Ошибка запроса (${response.status})`);
      }
      if (!response.body) throw new Error('Браузер не поддерживает потоковую передачу ответа.');

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let finalData = null;
      let streamError = null;

      const handleBlock = (block) => {
        let eventName = 'message';
        const dataLines = [];
        for (const line of block.replace(/\r/g, '').split('\n')) {
          if (line.startsWith('event:')) eventName = line.slice(6).trim();
          else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart());
        }
        if (!dataLines.length) return;
        let payload = {};
        try { payload = JSON.parse(dataLines.join('\n')); }
        catch (_) { return; }
        if (eventName === 'status') {
          updateStreamStatus(stream, payload.text || 'Обрабатываю запрос');
        } else if (eventName === 'delta') {
          stream.answer += payload.text || '';
          stream.content.textContent = stream.answer;
          $('chat-scroll').scrollTop = $('chat-scroll').scrollHeight;
        } else if (eventName === 'done') {
          finalData = payload;
        } else if (eventName === 'error') {
          streamError = payload.message || 'Не удалось обработать запрос';
        }
      };

      while (true) {
        const {value, done} = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, {stream: true});
        let separator;
        while ((separator = buffer.indexOf('\n\n')) >= 0) {
          const block = buffer.slice(0, separator);
          buffer = buffer.slice(separator + 2);
          handleBlock(block);
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) handleBlock(buffer);
      if (streamError) throw new Error(streamError);
      if (!finalData) throw new Error('Поток ответа завершился до получения итогового результата.');

      currentConversationId = finalData.conversation_id;
      finalizeStream(stream, finalData.answer, finalData.sources || []);
      $('current-title').textContent = question.length > 42 ? question.slice(0, 42) + '…' : question;
      updateQuota(finalData.quota);
      await loadConversationList();
      if (finalData.usage?.total_tokens) showToast(`Запрос обработан · ${finalData.usage.total_tokens.toLocaleString('ru-RU')} токенов`);
    } catch (error) {
      stream.activity.classList.add('status-settled');
      stream.activity.querySelector('.agent-activity-pulse')?.classList.add('failed');
      stream.status.textContent = 'Не удалось завершить запрос';
      if (!stream.answer) stream.content.textContent = error.message;
      showToast(error.message);
      try { const me = await api('/api/me'); csrfToken = me.csrf_token; updateQuota(me.usage); } catch (_) { /* session may have expired */ }
    } finally {
      setBusy(false);
      input.focus();
    }
  }


  function openPasswordModal(force = false) {
    $('password-modal').hidden = false;
    $('password-close').hidden = force;
    $('password-error').hidden = true;
    if (force) $('password-title').textContent = 'Установите новый пароль';
    else $('password-title').textContent = 'Изменение пароля';
  }

  async function initialize() {
    try {
      const me = await api('/api/me');
      csrfToken = me.csrf_token;
      currentUser = me.user;
      $('display-name').textContent = me.user.display_name;
      $('login-name').textContent = me.user.login;
      $('avatar').textContent = (me.user.display_name || 'П').slice(0,1).toUpperCase();
      updateQuota(me.usage);
      // A first-login session may only call /api/me, /api/password and /api/logout
      // until the temporary password has been changed. Do not request the conversation
      // list before showing the mandatory password-change dialog.
      if (me.user.must_change_password) {
        openPasswordModal(true);
        return;
      }
      await loadConversationList();
    } catch (_) {
      window.location.assign(appUrl('login'));
    }
  }

  $('chat-form').addEventListener('submit', (event) => { event.preventDefault(); sendMessage(input.value); });
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(input.value); }
  });
  input.addEventListener('input', () => { input.style.height = '30px'; input.style.height = `${Math.min(input.scrollHeight,180)}px`; });
  $('new-chat').addEventListener('click', createConversation);
  document.querySelectorAll('.suggestion').forEach((button) => button.addEventListener('click', () => sendMessage(button.dataset.prompt)));
  $('logout-button').addEventListener('click', async () => {
    try { await api('/api/logout', {method:'POST'}); } catch (_) { /* ignore */ }
    window.location.assign(appUrl('login'));
  });
  $('change-password-open').addEventListener('click', () => openPasswordModal(false));
  $('password-close').addEventListener('click', () => { if (!currentUser?.must_change_password) $('password-modal').hidden = true; });
  $('password-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const current = $('current-password').value;
    const next = $('new-password').value;
    const repeat = $('repeat-password').value;
    const error = $('password-error');
    error.hidden = true;
    if (next !== repeat) { error.textContent = 'Новые пароли не совпадают'; error.hidden = false; return; }
    try {
      await api('/api/password', {method:'POST', body:JSON.stringify({current_password:current,new_password:next})});
      currentUser.must_change_password = false;
      $('password-modal').hidden = true;
      $('password-form').reset();
      showToast('Пароль успешно изменён');
      try {
        await loadConversationList();
      } catch (loadError) {
        showToast(`Пароль изменён, но не удалось загрузить историю: ${loadError.message}`);
      }
    } catch (err) { error.textContent = err.message; error.hidden = false; }
  });

  initialize();
})();
