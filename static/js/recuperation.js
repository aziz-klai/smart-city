const cases = [...document.querySelectorAll('.digits input')];
function remplir(texte, depart) {
  const chiffres = texte.replace(/\D/g, '').slice(0, 6);
  if (chiffres.length === 6) depart = 0;
  for (const c of chiffres) {
    if (depart === 6) break;
    cases[depart++].value = c;
  }
  cases[Math.min(depart, 5)].select();
}
cases.forEach((champ, i) => {
  champ.maxLength = 6;
  champ.addEventListener('focus', () => champ.select());
  champ.addEventListener('paste', e => {
    e.preventDefault();
    remplir(e.clipboardData.getData('text'), i);
  });
  champ.addEventListener('input', () => {
    const texte = champ.value;
    champ.value = '';
    if (texte) remplir(texte, i);
  });
  champ.addEventListener('keydown', e => {
    if (e.key === 'Backspace' && !champ.value && i) {
      e.preventDefault();
      cases[i-1].value = '';
      cases[i-1].focus();
    }
  });
});
const temps = document.querySelector('#temps');
if (temps) {
  const bouton = document.querySelector('#renvoi');
  const decalage = Number(temps.dataset.now) - Date.now();
  const secondes = fin => Math.max(0, Math.ceil((fin - Date.now() - decalage) / 1000));
  const deux = n => String(n).padStart(2, '0');
  function actualiser() {
    const reste = secondes(temps.dataset.end);
    const attente = secondes(temps.dataset.resend);
    temps.textContent = reste ? 'Temps restant · ' + deux(Math.floor(reste/60)) + ':' + deux(reste%60) : 'Code expiré';
    bouton.disabled = attente > 0;
    bouton.textContent = attente ? 'Renvoyer le code dans ' + attente + ' s' : 'Renvoyer le code';
    if (reste) setTimeout(actualiser, 1000);
  }
  actualiser();
}
document.querySelectorAll('.secret button').forEach(bouton => {
  const champ = bouton.previousElementSibling;
  bouton.onclick = () => {
    const visible = champ.type === 'password';
    champ.type = visible ? 'text' : 'password';
    bouton.setAttribute('aria-pressed', String(visible));
    bouton.setAttribute('aria-label', (visible ? 'Masquer' : 'Afficher') + ' le mot de passe');
  };
});
const force = document.querySelector('#force');
if (force) {
  document.querySelector('#id_new_password1').addEventListener('input', e => {
    const p = e.target.value;
    const varietes = [/[a-z]/, /[A-Z]/, /[0-9]/, /[^a-zA-Z0-9]/].filter(r => r.test(p)).length;
    const score = p.length < 8 || new Set(p).size < 5 ? 1 :
      Math.min(4, 1 + Number(p.length >= 12) + Number(p.length >= 16) + Number(varietes >= 3));
    force.hidden = !p;
    force.querySelector('meter').value = score;
    force.querySelector('span').textContent = ['','Faible','Moyen','Bon','Très bon'][score];
  });
}
