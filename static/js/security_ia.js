(() => {
  const root = document.querySelector('#ia');
  const form = root.querySelector('#essai');
  const result = root.querySelector('#resultat');
  const bell = document.querySelector('#cloche-demo');
  const toast = root.querySelector('#ia-toast');
  let timer, revision = 0;
  function notify(text) {
    toast.textContent = text;
    clearTimeout(timer);
    timer = setTimeout(() => toast.textContent = '', 3500);
  }
  async function post(url, body) {
    const response = await fetch(url, {method:'POST', body, headers:{'X-Requested-With':'XMLHttpRequest'}});
    const data = await response.json();
    if (!response.ok) throw new Error(data.erreur || 'Action indisponible.');
    return data;
  }
  async function update() {
    const version = ++revision;
    try {
      const response = await fetch(location.href, {cache:'no-store'});
      const report = new DOMParser().parseFromString(await response.text(),'text/html').querySelector('#ia-report');
      if (!report) throw new Error();
      if (version === revision) root.querySelector('#ia-report').replaceWith(report);
    } catch { notify('Actualisation indisponible. Rechargez la page.'); }
  }
  document.addEventListener('ia-decision', update);
  async function performance() {
    const state = root.querySelector('#etat-ia');
    state.textContent = 'Chargement…';
    try {
      const response = await fetch(state.dataset.url);
      if (!response.ok) throw new Error();
      const data = await response.json();
      state.replaceChildren();
      const line = text => state.appendChild(document.createElement('p')).textContent = text;
      line('Source d’entraînement · '+data.source);
      line('Tentatives d’entraînement · '+(data.entrainement ?? 'Non renseigné'));
      if (data.secours) line('Le modèle synthétique analyse aussi les nouvelles tentatives réelles en attendant un modèle réel compatible.');
      const m = data.metriques;
      if (m) {
        const pct = n => n.toLocaleString('fr-FR',{style:'percent',maximumFractionDigits:2});
        line('Test chronologique · '+m.echantillons_test+' tentatives');
        line('Précision '+pct(m.precision)+' · Rappel '+pct(m.rappel)+' · F1-score '+pct(m.f1));
        if (m.matrice_confusion) {
          const [[vn,fp],[fn,vp]] = m.matrice_confusion;
          line('Matrice de confusion');
          line('Vrais négatifs '+vn+' · Faux positifs '+fp);
          line('Faux négatifs '+fn+' · Vrais positifs '+vp);
        }
      } else line('Mesures d’évaluation indisponibles.');
      line('Tentatives réelles disponibles · '+data.total);
      line('Entraînement réel manuel · 30 tentatives minimum. '+(data.manque_tentatives ?
        'Il en manque '+data.manque_tentatives+'.' : 'Seuil technique atteint.'));
    } catch { state.textContent = 'Informations indisponibles.'; }
  }
  root.addEventListener('click', async event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.open) {
      document.getElementById(button.dataset.open).showModal();
      if (button.dataset.open === 'perf') performance();
    }
    if (button.hasAttribute('data-close')) button.closest('dialog').close();
    if (button.id === 'reset-ia') {
      const body = new FormData(form);
      body.set('action','reinitialiser');
      try {
        const data = await post(bell.dataset.action,body);
        document.dispatchEvent(new CustomEvent('ia-notification',{detail:null}));
        form.reset();
        preview();
        notify(data.message);
        update();
      } catch (e) { notify(e.message); }
    }
  });
  function preview() {
    result.hidden = true;
    root.querySelector('#scenario').textContent = form.elements.scenario.value === 'habituelle'
      ? 'Heure habituelle du profil · Navigateur et IP connus · Aucun échec récent.'
      : '03 h 00 · Nouveau navigateur · Nouvelle adresse IP · Trois échecs récents.';
  }
  if (form) {
    form.onchange = preview;
    preview();
  }
  root.addEventListener('submit', async event => {
    const target = event.target;
    if (target !== form && !target.matches('.decision')) return;
    event.preventDefault();
    const body = new FormData(target);
    if (target !== form) body.set(bell ? 'action':'statut', event.submitter.value);
    const controls = Array.from(target.elements);
    controls.forEach(el => el.disabled = true);
    if (target === form) {
      result.hidden = false;
      result.textContent = 'Analyse en cours…';
    }
    try {
      const data = await post(target.action,body);
      if (target === form) {
        const risk = document.createElement('strong');
        risk.className = 'chip '+data.niveau;
        risk.textContent = 'Risque '+({faible:'faible',modere:'modéré',eleve:'élevé'})[data.niveau];
        result.replaceChildren(risk);
        for (const text of [data.verdict, data.indices, 'Heure simulée · '+data.date, 'Test effectué le '+data.execution]) {
          result.appendChild(document.createElement('p')).textContent = text;
        }
        if (data.notification) result.append('Notification disponible dans la cloche Démo.');
      } else {
        target.closest('dialog').close();
        notify(data.message);
      }
      if (bell) document.dispatchEvent(new CustomEvent('ia-notification',{detail:data.en_attente || null}));
      else document.dispatchEvent(new Event('ia-refresh'));
      await update();
    } catch (error) {
      if (target === form) result.textContent = error.message;
      else { target.closest('dialog').close(); notify(error.message); update(); }
    } finally { controls.forEach(el => el.disabled = false); }
  });
})();
