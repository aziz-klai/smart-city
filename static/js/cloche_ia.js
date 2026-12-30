(() => {
  const real = document.querySelector('#cloche-reelle');
  const bell = document.querySelector('#cloche-demo');
  const panel = document.querySelector('#detail-demo');
  const buttons = panel?.querySelectorAll('[data-action]');
  let current, pending, busy = false, timeout;
  function message(text) {
    const target = document.querySelector('#message-ia');
    target.textContent = text;
    clearTimeout(timeout);
    timeout = setTimeout(() => target.textContent = '', 3200);
  }
  function render(item) {
    current = item;
    bell.querySelector('b').textContent = item && !item.lue ? '1' : '';
    if (!item) {
      panel.close();
      return;
    }
    panel.querySelector('p').textContent = 'Utilisateur · '+(item.nom || item.profil)+'\nHeure simulée · '+item.date+
      (item.execution ? '\nTest effectué le '+item.execution+'\nConnexion '+(item.succes?'réussie':'échouée')+
       (item.habitude?' · Habitude '+item.habitude:'')+'\nÉchecs récents · '+item.echecs+
       '\nNavigateur · '+item.nav_etat+' · IP '+item.ip_etat.toLowerCase()+'e':'')+
      '\nNiveau de risque · '+(item.niveau === 'eleve' ? 'Élevé' : 'Modéré');
    const list = panel.querySelector('ul');
    list.replaceChildren();
    item.indices.forEach(i => list.appendChild(document.createElement('li')).textContent = i);
  }
  async function refresh() {
    if (document.hidden || pending || busy) return;
    const req = new AbortController();
    pending = req;
    try {
      const response = await fetch((bell || real).dataset.count, {signal:req.signal, cache:'no-store'});
      if (!response.ok || response.redirected) return;
      const data = await response.json();
      if (req.signal.aborted) return;
      if (bell) return render(data.demo);
      const n = data.alertes_non_lues;
      real.setAttribute('aria-label', 'Alertes de connexion : '+n+' non lues');
      let badge = real.querySelector('.notification-count');
      if (!n) badge?.remove();
      else {
        if (!badge) badge = real.appendChild(document.createElement('span'));
        badge.className = 'notification-count';
        badge.textContent = n;
      }
    } catch { /* Conserver les compteurs jusqu’au prochain cycle. */ }
    finally { if (pending === req) pending = null; }
  }
  async function act(action) {
    if (!current || busy) return;
    pending?.abort();
    busy = true;
    const error = panel.querySelector('[role=alert]');
    error.textContent = '';
    buttons.forEach(b => b.disabled = true);
    try {
      const body = new FormData(panel.querySelector('form'));
      body.set('id', current.id);
      body.set('action', action);
      const response = await fetch(bell.dataset.action, {method:'POST', body});
      if (!response.ok) throw new Error();
      const data = await response.json();
      render(data.demo);
      if (data.message) message(data.message);
      if (!data.demo) document.dispatchEvent(new Event('ia-decision'));
    } catch { error.textContent = 'Action indisponible. Réessayez.'; }
    finally {
      busy = false;
      buttons.forEach(b => b.disabled = false);
    }
  }
  if (bell) {
    bell.onclick = () => {
      if (!current) return message('Aucune notification de démonstration en attente.');
      panel.showModal();
      if (!current.lue) act('lire');
    };
    buttons.forEach(b => b.onclick = () => act(b.dataset.action));
    document.addEventListener('ia-notification', event => {
      pending?.abort();
      render(event.detail);
    });
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) pending?.abort();
    else refresh();
  });
  document.addEventListener('ia-refresh', () => {
    pending?.abort();
    pending = null;
    refresh();
  });
  window.addEventListener('pageshow', refresh);
  setInterval(refresh, 15000);
})();
