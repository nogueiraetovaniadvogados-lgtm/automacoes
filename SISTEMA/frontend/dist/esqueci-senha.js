/* "Esqueci minha senha" na tela de login (01/12/2026).
   Acrescenta o link embaixo do botao Entrar; o clique troca o cartao de login por um cartao que pede o
   e-mail e chama POST /api/auth/esqueci-senha. O link que chega por e-mail abre /redefinir-senha.html. */
(function () {
  if (window.__escEsqueciSenha) return;
  window.__escEsqueciSenha = true;

  var css = document.createElement('style');
  css.textContent =
    '.esc-esqueci-link{display:block;margin:14px auto 0;background:none;border:0;padding:4px;cursor:pointer;' +
    'font:500 13px Montserrat,system-ui,sans-serif;color:inherit;opacity:.75;text-decoration:underline}' +
    '.esc-esqueci-link:hover{opacity:1}' +
    '.esc-esqueci-msg{margin:12px 0 0;font:500 13px/1.5 Montserrat,system-ui,sans-serif}' +
    '.esc-esqueci-msg.ok{color:#7ee2a8}.esc-esqueci-msg.erro{color:#ff8a8a}';
  document.head.appendChild(css);

  function montar(form) {
    if (form.__escEsqueci) return;
    form.__escEsqueci = true;
    var botao = form.querySelector('button');

    var link = document.createElement('button');
    link.type = 'button';
    link.className = 'esc-esqueci-link';
    link.textContent = 'Esqueci minha senha';
    form.appendChild(link);

    var card = document.createElement('form');
    card.className = form.className;
    card.style.display = 'none';
    card.innerHTML =
      '<h2>Esqueci minha senha</h2>' +
      '<p class="sub">Informe o e-mail que você usa para entrar. Enviaremos um link para criar uma senha nova.</p>' +
      '<div class="field"><label>E-mail</label><input type="email" required placeholder="seu e-mail de acesso"></div>' +
      '<button class="btn btn-block" type="submit">Enviar link</button>' +
      '<p class="esc-esqueci-msg" role="status"></p>' +
      '<button type="button" class="esc-esqueci-link">Voltar para o login</button>';
    form.parentNode.insertBefore(card, form.nextSibling);

    var campo = card.querySelector('input');
    var enviar = card.querySelector('button[type=submit]');
    var msg = card.querySelector('.esc-esqueci-msg');

    link.addEventListener('click', function () {
      var atual = form.querySelector('input[type=email]');
      campo.value = (atual && atual.value) || '';
      msg.textContent = ''; msg.className = 'esc-esqueci-msg';
      form.style.display = 'none'; card.style.display = '';
      campo.focus();
    });
    card.querySelector('button[type=button]').addEventListener('click', function () {
      card.style.display = 'none'; form.style.display = '';
    });
    card.addEventListener('submit', function (ev) {
      ev.preventDefault();
      enviar.disabled = true; enviar.textContent = 'Enviando...';
      msg.textContent = ''; msg.className = 'esc-esqueci-msg';
      fetch('/api/auth/esqueci-senha', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: campo.value })
      }).then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, j: j }; });
      }).then(function (x) {
        msg.textContent = x.ok ? (x.j.mensagem || 'Pedido recebido. Confira o seu e-mail.')
                               : (x.j.detail || 'Não foi possível enviar agora. Tente de novo.');
        msg.className = 'esc-esqueci-msg ' + (x.ok ? 'ok' : 'erro');
      }).catch(function () {
        msg.textContent = 'Sem conexão com o sistema. Tente de novo.';
        msg.className = 'esc-esqueci-msg erro';
      }).then(function () {
        enviar.disabled = false; enviar.textContent = 'Enviar link';
      });
    });
    if (botao) botao.addEventListener('click', function () { card.style.display = 'none'; });
  }

  function procurar() {
    if (!/\/login\/?$/.test(location.pathname)) return;
    var form = document.querySelector('form.login-card');
    if (form && form.querySelector('input[type=password]')) montar(form);
  }
  new MutationObserver(procurar).observe(document.documentElement, { childList: true, subtree: true });
  procurar();
})();
