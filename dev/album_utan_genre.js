// Album utan egen genre -> kopieras som JSON till Claude (för genre-arket i Excel).
// Kör i konsolen (F12) på https://ukeitaro0.github.io/spotify-hylla/ på datorn, med "Årslistor 2012–2026" valt.
// Läser bara det som redan är inläst i appen. Gör inga Spotify-anrop och ändrar inget.
(() => {
  if (curId !== LIB) { console.warn('Välj "Årslistor 2012–2026" först och kör igen.'); return; }
  const rows = albums.filter(a => { const o = ownFor(a.id); return !o.main && !(o.subs || []).length; })
    .map(a => [a.id, a.artist, a.name, (a.date || '').slice(0, 4), a.items.length]);
  const out = JSON.stringify(rows);
  if (typeof copy === 'function') copy(out); else window.__albumRows = out;
  console.log(`${rows.length} av ${albums.length} album saknar egen genre. Kopierat – klistra in i chatten.`);
})();
