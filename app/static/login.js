(() => {
  const APP_BASE_URL = document.querySelector('base')?.href || new URL('/', window.location.href).href;
  const appUrl = (path) => new URL(String(path).replace(/^\/+/, ''), APP_BASE_URL).toString();
  const form = document.getElementById('login-form');
  const errorBox = document.getElementById('login-error');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    errorBox.hidden = true;
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    button.textContent = 'Проверка...';
    try {
      const response = await fetch(appUrl('api/login'), {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          login: document.getElementById('login').value,
          password: document.getElementById('password').value
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Не удалось войти');
      window.location.assign(appUrl(''));
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
      button.textContent = 'Войти';
    }
  });
})();
