/* Idiolect leaderboard. Plain JavaScript, no dependencies.
   Reads data/leaderboard.json (built from leaderboard/tracks.json and leaderboard/entries.json)
   and draws every table from it. All text from the data is escaped before it is shown. */
(() => {
  'use strict';
  window.IdiolectReady = true; // the page shows all of its text, unstyled by tabs, if this script never runs

  const REPO = 'https://github.com/mores-research/idiolect-bench'; // used when the data file cannot be read
  const RANKED = new Set(['verified', 'paper', 'author-results', 'maintainer-run', 'maintainer']);
  const STATUS = {
    verified: 'Verified', paper: 'Published', 'author-results': "Authors' results", 'maintainer-run': 'Maintainer run',
    maintainer: 'Maintainer entry', 'self-reported': 'Self-reported', reference: 'Reference',
  };
  const TYPE = { 'person-model': 'Person model', 'population-model': 'Population model', llm: 'Language model', other: 'Other' };
  const PAGES = ['leaderboard', 'tracks', 'protocol', 'submit'];
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const LONG_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const safeUrl = u => (typeof u === 'string' && /^https:\/\/[^\s"'<>`\\]+$/.test(u) ? u : '');

  let D = null;
  const state = { page: 'leaderboard', view: 'summary', type: 'all', sort: 'score', unranked: true };
  const repoUrl = () => safeUrl(D && D.repo) || REPO;
  // Results of an action are written here for screen readers (a visually hidden role="status" element).
  const say = msg => { const el = $('live'); if (el) { el.textContent = ''; setTimeout(() => { el.textContent = msg; }, 30); } };

  /* ---------- data helpers ---------- */
  const track = id => D.tracks.find(t => t.id === id);
  const isRanked = r => RANKED.has(r.status);
  const rowsFor = tid => D.entries.filter(e => e.results && e.results[tid]).map(e => ({ e, r: e.results[tid] }));
  const rnd = (v, dec) => Math.round(v * 10 ** dec + 1e-7) / 10 ** dec; // half rounds up
  // Scores are compared at the precision the track prints, so two scores that look the same share a rank.
  const shown = (t, r) => rnd(r.score, t.decimals);
  const better = (t, a, b) => (t.higher_is_better ? b - a : a - b); // sort comparator: best first
  const byScore = t => (a, b) => better(t, shown(t, a.r), shown(t, b.r));

  function ranksFor(tid) {
    const t = track(tid);
    const xs = rowsFor(tid).filter(x => isRanked(x.r)).sort(byScore(t));
    const out = new Map();
    let rank = 0, prev = null;
    xs.forEach((x, i) => { const v = shown(t, x.r); if (v !== prev) { rank = i + 1; prev = v; } out.set(x.e.id, rank); });
    return out;
  }

  const fmt = (v, dec) => (typeof v === 'number' && isFinite(v) ? rnd(v, dec).toFixed(dec) : '–');
  function fmtP(p) {
    if (typeof p !== 'number' || !(p > 0)) return '–';
    // The thresholds sit just under each unit so that 999.6M reads 1B, not 1000M.
    if (p >= 999.5e6) { const b = p / 1e9; return (b >= 10 || Math.abs(b - Math.round(b)) < 0.05 ? b.toFixed(0) : b.toFixed(1)) + 'B'; }
    if (p >= 999.5e3) { const m = p / 1e6; return (m >= 10 ? m.toFixed(0) : m.toFixed(1)) + 'M'; }
    if (p >= 999.5) return (p / 1e3).toFixed(0) + 'k';
    return String(Math.round(p));
  }
  const monthYear = d => { const m = /^(\d{4})-(\d{2})/.exec(d || ''); return m ? `${MONTHS[+m[2] - 1]} ${m[1]}` : '–'; };
  const longDate = d => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(d || ''); return m ? `${+m[3]} ${LONG_MONTHS[+m[2] - 1]} ${m[1]}` : ''; };
  const letter = i => { let s = ''; i += 1; while (i > 0) { s = String.fromCharCode(97 + (i - 1) % 26) + s; i = Math.floor((i - 1) / 26); } return s; };

  function sysCell(e, r, noteKey) {
    const u = safeUrl(e.url);
    const name = u ? `<a href="${esc(u)}" rel="noopener nofollow">${esc(e.name)}</a>` : esc(e.name);
    const bits = [e.team, TYPE[e.type] || e.type];
    return `${name}${e.maintainer ? '<span title="Maintainer entry">†</span>' : ''}${noteKey ? `<sup>${noteKey}</sup>` : ''}`
      + `<small>${esc(bits.filter(Boolean).join(' · '))}</small>`;
  }

  /* ---------- leaderboard: summary ---------- */
  function renderSummary() {
    const body = D.tracks.map(t => {
      const ranks = ranksFor(t.id);
      const ranked = rowsFor(t.id).filter(x => isRanked(x.r)).sort(byScore(t));
      const lead = ranked[0];
      // Every system that shares the top score leads; with more than two, the count is shown instead of the names.
      const top = lead ? ranked.filter(x => shown(t, x.r) === shown(t, lead.r)) : [];
      const leaders = top.length > 2 ? `${top.length} systems tied` : top.map(x => esc(x.e.name) + (x.e.maintainer ? '†' : '')).join('; ');
      const own = ranked.find(x => x.e.maintainer);
      const ownUn = own ? null : rowsFor(t.id).filter(x => x.e.maintainer).sort(byScore(t))[0];
      const arrow = t.higher_is_better ? '↑' : '↓';
      return `<tr>
        <td class="nw"><a href="#leaderboard/${esc(t.id)}">${esc(t.name)}</a></td>
        <td class="nw">${esc(t.metric)} ${arrow}</td>
        <td class="sys">${lead ? leaders : '–'}</td>
        <td class="num best">${lead ? fmt(lead.r.score, t.decimals) : '–'}</td>
        <td class="sys">${own ? esc(own.e.name) + '†' : ownUn ? esc(ownUn.e.name) + '†' : '–'}</td>
        <td class="num">${own ? fmt(own.r.score, t.decimals) : ownUn ? fmt(ownUn.r.score, t.decimals) : '–'}</td>
        <td class="num nw">${own ? `${ranks.get(own.e.id)} of ${ranked.length}` : ownUn ? 'not ranked' : '–'}</td>
      </tr>`;
    }).join('');
    const nRes = D.entries.reduce((n, e) => n + Object.keys(e.results || {}).length, 0);
    $('board').innerHTML = `
      <figure>
        <div class="scroll"><table>
          <caption><span class="cap"><b>Table 1.</b> The state of each track: the leading ranked system, and the best entry from the maintainers (†) with its rank. ↑ higher is better, ↓ lower is better. Scores are not comparable across tracks.</span></caption>
          <thead><tr><th>Track</th><th>Metric</th><th>Leading system</th><th class="num">Score</th><th>Best maintainer entry</th><th class="num">Score</th><th class="num">Rank</th></tr></thead>
          <tbody>${body}</tbody>
        </table></div>
      </figure>
      <p class="note">${D.entries.length} systems and ${nRes} results are listed. Choose a track above for its full table, the size of each model and the notes on every entry. Version ${esc(D.version)} gives no overall rank across tracks.</p>
      <p class="note">† Entries from Mores Research, which maintains this board. They are run and scored by the maintainers themselves; see <a href="#protocol">Protocol</a>, section 5.</p>`;
  }

  /* ---------- leaderboard: one track ---------- */
  function trackRows(t) {
    const ranks = ranksFor(t.id);
    let xs = rowsFor(t.id).filter(x => state.type === 'all' || x.e.type === state.type);
    const cmp = {
      score: byScore(t),
      date: (a, b) => String(b.r.date).localeCompare(String(a.r.date)) || byScore(t)(a, b),
      params: (a, b) => (a.r.params ?? Infinity) - (b.r.params ?? Infinity) || byScore(t)(a, b),
    }[state.sort];
    const ranked = xs.filter(x => isRanked(x.r)).sort(cmp);
    const un = xs.filter(x => !isRanked(x.r)).sort(cmp);
    return { ranks, ranked, un };
  }

  function renderTrack(tid, focusId) {
    const t = track(tid);
    const n = D.tracks.indexOf(t) + 2;
    const { ranks, ranked, un } = trackRows(t);
    const extra = t.extra_columns || [];
    const ncol = 6 + extra.length;
    const notes = [];
    const noteKey = r => { if (!r.notes) return ''; let i = notes.indexOf(r.notes); if (i < 0) i = notes.push(r.notes) - 1; return letter(i); }; // rows with the same note share a letter

    // best value per column among ranked rows (shown in bold)
    const all = rowsFor(tid).filter(x => isRanked(x.r));
    const bestScore = all.length ? all.map(x => shown(t, x.r)).sort((a, b) => better(t, a, b))[0] : null;
    const bestExtra = {};
    for (const c of extra) {
      if (c.plain) continue; // a column that is not a score (for example a standard error)
      const hi = c.higher_is_better ?? t.higher_is_better;
      const vs = all.map(x => x.r.extra?.[c.key]).filter(v => typeof v === 'number');
      if (vs.length) bestExtra[c.key] = hi ? Math.max(...vs) : Math.min(...vs);
    }

    const row = (x, ranked_) => {
      const { e, r } = x;
      const key = noteKey(r);
      return `<tr class="${ranked_ ? '' : 'unranked'}">
        <td class="num">${ranked_ ? ranks.get(e.id) : '–'}</td>
        <td class="sys">${sysCell(e, r, key)}</td>
        <td class="num">${fmtP(r.params)}</td>
        ${extra.map(c => { const v = r.extra?.[c.key]; return `<td class="num${ranked_ && typeof v === 'number' && v === bestExtra[c.key] ? ' best' : ''}">${fmt(v, c.decimals)}</td>`; }).join('')}
        <td class="num${ranked_ && shown(t, r) === bestScore ? ' best' : ''}">${fmt(r.score, t.decimals)}</td>
        <td class="st">${esc(STATUS[r.status] || r.status)}</td>
        <td class="nw">${monthYear(r.date)}</td>
      </tr>`;
    };
    let body = ranked.map(x => row(x, true)).join('');
    if (state.unranked && un.length) {
      body += `<tr class="grp"><td colspan="${ncol}">Not ranked: self-reported entries, baselines, and references measured on a different sample, on part of the test set, or with a different protocol</td></tr>`;
      body += un.map(x => row(x, false)).join('');
    }
    if (!body) body = `<tr><td colspan="${ncol}" class="mut">No entries match this filter.</td></tr>`;
    const arrow = t.higher_is_better ? '↑' : '↓';
    const hidden = !state.unranked && un.length ? ` ${un.length} unranked ${un.length === 1 ? 'entry is' : 'entries are'} hidden.` : '';

    $('board').innerHTML = `
      <div class="thead"><h2>${esc(t.title)}</h2><p>${esc(t.task)}</p></div>
      <div class="ctl">
        <label>Type <select id="ftype">
          <option value="all">All</option><option value="person-model">Person models</option>
          <option value="population-model">Population models</option><option value="llm">Language models</option><option value="other">Other</option>
        </select></label>
        <label>Sort by <select id="fsort"><option value="score">Score</option><option value="date">Newest</option><option value="params">Smallest model</option></select></label>
        <label><input type="checkbox" id="funr"> Show unranked</label>
        <span class="push"><button class="link" type="button" id="copy">Copy as CSV</button> · <a href="data/leaderboard.json">JSON</a></span>
      </div>
      <figure>
        <div class="scroll"><table id="tbl">
          <caption><span class="cap"><b>Table ${n}.</b> ${esc(t.caption)}${hidden}</span></caption>
          <thead><tr><th class="num">#</th><th>System</th><th class="num">Params</th>
            ${extra.map(c => `<th class="num"${c.help ? ` title="${esc(c.help)}"` : ''}>${esc(c.label)}</th>`).join('')}
            <th class="num">${esc(t.metric)} ${arrow}</th><th>Source</th><th>Date</th></tr></thead>
          <tbody>${body}</tbody>
        </table></div>
        <ul class="fn">
          ${notes.map((txt, i) => `<li><span class="k">${letter(i)}</span>${esc(txt)}</li>`).join('')}
          <li><span class="k">†</span>Entry from the maintainers (Mores Research), run and scored by the maintainers.</li>
        </ul>
      </figure>
      <figure class="chart" id="chartfig" hidden>
        <svg id="chart" role="img" aria-label="Score against model size"></svg>
        <figcaption class="below"><b>Figure ${n - 1}.</b> ${esc(t.metric)} against model size (parameters at prediction time, log scale). Squares are maintainer entries; hollow marks are not ranked. Entries without a known size are left out.<span id="chartnote"></span></figcaption>
      </figure>
      <div class="prose">
        <h3>Notes on this track</h3>
        <ul>${(t.notes || []).map(x => `<li>${esc(x)}</li>`).join('')}
          <li>Full specification: <a href="${esc(repoUrl())}/blob/main/${esc(t.spec)}">${esc(t.spec)}</a>.</li></ul>
      </div>`;

    $('ftype').value = state.type; $('fsort').value = state.sort; $('funr').checked = state.unranked;
    // A change redraws the table and with it these controls, so focus is put back on the one that was used.
    $('ftype').onchange = e => { state.type = e.target.value; renderTrack(tid, 'ftype'); };
    $('fsort').onchange = e => { state.sort = e.target.value; renderTrack(tid, 'fsort'); };
    $('funr').onchange = e => { state.unranked = e.target.checked; renderTrack(tid, 'funr'); };
    $('copy').onclick = () => copyCsv(t, ranked, state.unranked ? un : [], ranks);
    drawChart(t, ranked.concat(state.unranked ? un : []));
    if (focusId && $(focusId)) {
      $(focusId).focus();
      const n = ranked.length + (state.unranked ? un.length : 0);
      say(`${n} ${n === 1 ? 'entry' : 'entries'} shown.`);
    }
  }

  function copyCsv(t, ranked, un, ranks) {
    const extra = t.extra_columns || [];
    const q = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
    // Free text that starts like a spreadsheet formula gets a leading apostrophe, so it is opened as text.
    const txt = v => { const s = String(v ?? ''); return /^[=+\-@\t\r]/.test(s) ? "'" + s : s; };
    const head = ['rank', 'system', 'team', 'type', 'maintainer', 'params', ...extra.map(c => c.key), t.id, 'status', 'date', 'notes', 'url'];
    const line = (x, rk) => [rk, txt(x.e.name), txt(x.e.team), x.e.type, x.e.maintainer ? 'yes' : 'no', x.r.params ?? '', ...extra.map(c => x.r.extra?.[c.key] ?? ''),
      x.r.score, x.r.status, x.r.date, txt(x.r.notes), safeUrl(x.e.url)].map(q).join(',');
    const text = [head.map(q).join(','), ...ranked.map(x => line(x, ranks.get(x.e.id))), ...un.map(x => line(x, ''))].join('\n');
    const btn = $('copy');
    const done = msg => { btn.textContent = msg; say(msg === 'Copied' ? 'The table was copied as CSV.' : 'The browser blocked the copy.'); setTimeout(() => { btn.textContent = 'Copy as CSV'; }, 1600); };
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(() => done('Copied'), () => done('Copy was blocked'));
  }

  /* ---------- chart: score against model size ---------- */
  let chartJob = null;
  function drawChart(t, xs) {
    chartJob = () => drawChart(t, xs);
    const fig = $('chartfig'), svg = $('chart');
    if (!fig || !svg) return;
    const pts = xs.filter(x => typeof x.r.params === 'number' && x.r.params > 0).map(x => ({ x: x.r.params, y: x.r.score, e: x.e, r: x.r }));
    if (pts.length < 2) { fig.hidden = true; return; }
    fig.hidden = false;
    const W = Math.max(320, Math.round(fig.clientWidth || 720)), H = 330, pl = 58, pr = 16, pt = 12, pb = 44;
    const lg = Math.log10;
    let xa = Math.floor(lg(Math.min(...pts.map(p => p.x))) - 0.15), xb = Math.ceil(lg(Math.max(...pts.map(p => p.x))) + 0.15);
    if (xb - xa < 1) xb = xa + 1;
    let ya = Math.min(...pts.map(p => p.y)), yb = Math.max(...pts.map(p => p.y));
    const pad = (yb - ya || Math.abs(ya) * 0.02 || 1) * 0.14; ya -= pad; yb += pad;
    const X = v => pl + (W - pl - pr) * (lg(v) - xa) / (xb - xa);
    const Y = v => pt + (H - pt - pb) * (yb - v) / (yb - ya);
    const ink = '#111', mut = '#595959';
    let g = `<line x1="${pl}" y1="${pt}" x2="${pl}" y2="${H - pb}" stroke="${ink}" stroke-width=".75"/><line x1="${pl}" y1="${H - pb}" x2="${W - pr}" y2="${H - pb}" stroke="${ink}" stroke-width=".75"/>`;
    for (let k = xa; k <= xb; k++) {
      const x = X(10 ** k);
      g += `<line x1="${x}" x2="${x}" y1="${H - pb}" y2="${H - pb + 5}" stroke="${ink}" stroke-width=".75"/><text x="${x}" y="${H - pb + 19}" text-anchor="middle" font-size="12.5" fill="${mut}">${fmtP(10 ** k)}</text>`;
    }
    const ydec = Math.min(4, Math.max(1, t.decimals > 2 ? 3 : (yb - ya < 2 ? 2 : 1)));
    for (let i = 0; i <= 4; i++) {
      const v = ya + (yb - ya) * i / 4, y = Y(v);
      g += `<line x1="${pl - 5}" x2="${pl}" y1="${y}" y2="${y}" stroke="${ink}" stroke-width=".75"/><text x="${pl - 9}" y="${y + 4}" text-anchor="end" font-size="12.5" fill="${mut}">${v.toFixed(ydec)}</text>`;
    }
    g += `<text x="${(pl + W - pr) / 2}" y="${H - 6}" text-anchor="middle" font-size="13" fill="${ink}">Parameters (log scale)</text>`
      + `<text transform="translate(14 ${(pt + H - pb) / 2}) rotate(-90)" text-anchor="middle" font-size="13" fill="${ink}">${esc(t.metric)} (${t.higher_is_better ? 'higher' : 'lower'} is better)</text>`;
    // Markers first, so that labels can keep clear of them.
    const placed = [];
    pts.forEach(p => {
      p.px = X(p.x); p.py = Y(p.y);
      const own = p.e.maintainer, fill = isRanked(p.r) ? ink : '#fff', tip = `<title>${esc(p.e.name)}: ${fmt(p.y, t.decimals)}</title>`;
      g += own ? `<rect x="${p.px - 4.5}" y="${p.py - 4.5}" width="9" height="9" fill="${fill}" stroke="${ink}">${tip}</rect>`
               : `<circle cx="${p.px}" cy="${p.py}" r="4.5" fill="${fill}" stroke="${ink}">${tip}</circle>`;
      placed.push({ x0: p.px - 6, x1: p.px + 6, y0: p.py - 6, y1: p.py + 6, p });
    });
    // Labels: maintainer entries first, then the best scores. A label that would sit on another one is left
    // out when the plot is crowded; the point keeps its tooltip and the table above has every name.
    // A label beside its point must be nearer to that point than to any other; a label moved up or down
    // gets a thin line to its point, so that a name is never read against the wrong marker.
    const better = (u, v) => t.higher_is_better ? v.y - u.y : u.y - v.y;
    const crowded = pts.length > 8;
    const gap = (q, b) => Math.hypot(Math.max(b.x0 - q.px, 0, q.px - b.x1), Math.max(b.y0 - q.py, 0, q.py - b.y1));
    let hidden = 0, lines = '';
    [...pts].sort((u, v) => (v.e.maintainer - u.e.maintainer) || better(u, v)).forEach(p => {
      const own = p.e.maintainer;
      const label = (p.e.name.length > 34 ? p.e.name.slice(0, 33) + '…' : p.e.name) + (own ? '†' : '');
      const wEst = label.length * 6.3 + 6;
      const tryAt = (right, dy) => {
        const x0 = right ? p.px + 9 : p.px - 9 - wEst, yy = p.py + 4 + dy;
        if (x0 < pl + 2 || x0 + wEst > W - pr || yy < pt + 10 || yy > H - pb - 4) return null;
        const box = { x0, x1: x0 + wEst, y0: yy - 11, y1: yy + 3 };
        const hit = placed.some(q => q.p !== p && !(box.x1 < q.x0 || box.x0 > q.x1 || box.y1 < q.y0 || box.y0 > q.y1));
        if (hit) return null;
        if (dy === 0 && pts.some(q => q !== p && gap(q, box) < gap(p, box) + 4)) return null;
        return { box, lx: right ? p.px + 9 : p.px - 9, yy, right, lead: dy !== 0 };
      };
      let spot = null;
      for (const dy of [0, -14, 14, -28, 28]) { spot = tryAt(true, dy) || tryAt(false, dy); if (spot) break; }
      if (!spot && !crowded) {
        const right = p.px + 9 + wEst < W - pr, yy = Math.min(H - pb - 4, Math.max(pt + 10, p.py + 4));
        spot = { box: { x0: right ? p.px + 9 : p.px - 9 - wEst, x1: right ? p.px + 9 + wEst : p.px - 9, y0: yy - 11, y1: yy + 3 }, lx: right ? p.px + 9 : p.px - 9, yy, right };
      }
      if (!spot) { hidden += 1; return; }
      placed.push(spot.box);
      if (spot.lead) lines += `<line x1="${p.px}" y1="${p.py}" x2="${spot.lx + (spot.right ? -2 : 2)}" y2="${spot.yy - 4}" stroke="${mut}" stroke-width=".6"/>`;
      g += `<text x="${spot.lx}" y="${spot.yy}" text-anchor="${spot.right ? 'start' : 'end'}" font-size="12.5" fill="${ink}">${esc(label)}</text>`;
    });
    g = lines + g; // leader lines sit under the markers and the text
    const note = $('chartnote');
    if (note) note.textContent = hidden ? ` ${hidden} of ${pts.length} points are not labelled, to keep the plot readable; every entry is named in the table above.` : '';
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.setAttribute('aria-label', `${t.metric} against model size for ${pts.length} entries; the table above has the same numbers.`);
    svg.innerHTML = g;
  }
  let resizeTimer = null;
  window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (state.page === 'leaderboard' && state.view !== 'summary' && chartJob) chartJob(); }, 120); });

  /* ---------- tracks page ---------- */
  function renderTracksPage() {
    $('trackcards').innerHTML = D.tracks.map(t => `
      <div class="track">
        <h3>${esc(t.title)}</h3>
        <dl class="spec">
          <dt>Task</dt><dd>${esc(t.task)}</dd>
          <dt>Data</dt><dd>${esc(t.data)}</dd>
          <dt>The model may see</dt><dd>${esc(t.context || '')}</dd>
          <dt>Scored on</dt><dd>${esc(t.scored_on || '')}</dd>
          <dt>Metric</dt><dd>${esc(t.metric)}; ${t.higher_is_better ? 'higher' : 'lower'} is better.</dd>
          <dt>Predictions file</dt><dd>${esc(t.predictions || '')}</dd>
          <dt>Verification</dt><dd>${t.verifiable ? 'An outside entry can be verified from its predictions file.' : 'An outside entry cannot be verified from a predictions file in this version.'} ${esc(t.verify_note || '')}</dd>
          <dt>Results</dt><dd><a href="#leaderboard/${esc(t.id)}">${rowsFor(t.id).length} entries</a></dd>
          <dt>Full specification</dt><dd><a href="${esc(repoUrl())}/blob/main/${esc(t.spec)}">${esc(t.spec)}</a></dd>
        </dl>
      </div>`).join('');
  }

  /* ---------- routing ---------- */
  function route() {
    const [p, v] = location.hash.replace(/^#/, '').split('/');
    state.page = PAGES.includes(p) ? p : 'leaderboard';
    state.view = state.page === 'leaderboard' && D && D.tracks.some(t => t.id === v) ? v : 'summary';
    for (const name of PAGES) $('s-' + name).classList.toggle('on', name === state.page);
    const mark = (a, on, value) => { if (on) a.setAttribute('aria-current', value); else a.removeAttribute('aria-current'); };
    for (const a of $('nav').children) mark(a, a.getAttribute('href') === '#' + state.page, 'page');
    $('titleblock').hidden = state.view !== 'summary';
    if (!D) return;
    if (state.page === 'leaderboard') {
      // The track links are built once and kept, so keyboard focus stays on the link that was used.
      if (!$('switch').children.length) {
        $('switch').innerHTML = [['summary', 'Summary'], ...D.tracks.map(t => [t.id, t.name])]
          .map(([id, name]) => `<a href="#leaderboard${id === 'summary' ? '' : '/' + esc(id)}" data-view="${esc(id)}">${esc(name)}</a>`).join('');
      }
      for (const a of $('switch').children) mark(a, a.dataset.view === state.view, 'true');
      if (state.view === 'summary') renderSummary(); else renderTrack(state.view);
    }
    document.title = (state.page === 'leaderboard' ? (state.view === 'summary' ? '' : track(state.view).name + ' · ') : state.page[0].toUpperCase() + state.page.slice(1) + ' · ') + 'Idiolect leaderboard';
  }
  window.addEventListener('hashchange', () => { route(); window.scrollTo(0, 0); });

  /* ---------- submit form ---------- */
  // The three checks below mirror scripts/common.py and scripts/parse_issue.py, so that an entry which
  // passes here also passes the bot. tests/test_site_form.py runs both on the same inputs.
  function parseParams(s) {
    let t = String(s).trim();
    if (/^[0-9]{1,3}(,[0-9]{3})+$/.test(t)) t = t.replace(/,/g, ''); // a comma only as a thousands separator
    const m = /^([0-9]+(?:\.[0-9]+)?)\s*([kKmMbB])?$/.exec(t);
    if (!m) return null;
    const n = +m[1] * ({ k: 1e3, m: 1e6, b: 1e9 }[(m[2] || '').toLowerCase()] || 1);
    return n >= 1 && n <= 1e13 && Math.abs(n - Math.round(n)) < 1e-6 ? Math.round(n) : null;
  }
  const isHttpsUrl = u => typeof u === 'string' && u.length <= 300 && /^https:\/\/[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:[/?#][^\s<>"'`\\]*)?$/.test(u);
  const toNum = s => (/^[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)$/.test(s) ? Number(s) : NaN);
  function readNum(id) {
    const s = $(id).value.trim().replace(/%$/, '').trim();
    if (!s) return null;
    return toNum(s);
  }
  const today = () => { const d = new Date(), z = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}`; };
  function setupForm() {
    $('form').addEventListener('submit', ev => {
      ev.preventDefault();
      const need = [];
      const s = {
        system_name: $('f_name').value.trim(), team: $('f_team').value.trim(), paper_or_repo_url: $('f_url').value.trim(),
        date: today(), model_type: $('f_type').value, base_model: $('f_base').value.trim(), params: parseParams($('f_params').value),
        scores: {}, predictions_files: $('f_preds').value.trim(), uses_external_data: $('f_ext').checked,
        declarations: { no_test_people_in_training: $('f_a1').checked, numbers_from_predictions_files: $('f_a2').checked },
        notes: $('f_notes').value.trim(),
      };
      if (!s.system_name) need.push('a system name');
      if (!s.team) need.push('a team, lab or developer');
      if (!isHttpsUrl(s.paper_or_repo_url)) need.push('a paper or repo link that starts with https:// (no port number)');
      if (s.params == null) need.push('the parameter count as a whole number, like 79M or 1.5B');
      const range = (id, key, lo, hi, what) => { const v = readNum(id); if (v == null) return; if (isNaN(v) || v < lo || v > hi) need.push(what); else s.scores[key] = v; };
      range('f_chess', 'chess', 0, 100, 'a chess accuracy between 0 and 100');
      range('f_psych101', 'psych101', 0, 10, 'a Psych-101 NLL between 0 and 10');
      range('f_eye', 'eyebench_dyslexia', 0, 100, 'an AUROC between 0 and 100');
      const tk = $('f_ttk').value.trim();
      if (tk) {
        const a = tk.split(/[,;/\s]+/).filter(Boolean).map(x => toNum(x.replace(/%$/, '')));
        if (a.length !== 4 || a.some(v => !isFinite(v) || v < 0 || v > 100)) need.push('four time-to-know accuracies between 0 and 100');
        else s.scores.time_to_know = { K1: a[0], K5: a[1], K10: a[2], K20: a[3] };
      }
      if (!Object.keys(s.scores).length && !need.some(x => /accuracy|NLL|AUROC|accuracies/.test(x))) need.push('at least one track score');
      if (!s.predictions_files) need.push('links to your predictions files');
      const untick = !$('f_a1').checked || !$('f_a2').checked;
      if (need.length || untick) {
        $('ferr').textContent = [need.length ? 'Please add ' + need.join('; ') + '.' : '', untick ? 'Please tick the first two declarations.' : ''].filter(Boolean).join(' ');
        $('out').hidden = true; return;
      }
      if (!D) { // without the data file the page cannot say which tracks exist; the form on GitHub still works
        $('ferr').textContent = 'The leaderboard data did not load, so this check cannot run. Reload the page, or use the submission form on GitHub directly.';
        $('out').hidden = true; return;
      }
      $('ferr').textContent = '';
      const ttk = s.scores.time_to_know;
      const q = new URLSearchParams({
        template: 'submission.yml', title: '[Submission] ' + s.system_name,
        system_name: s.system_name, team: s.team, url: s.paper_or_repo_url, model_type: s.model_type, base_model: s.base_model,
        params: $('f_params').value.trim(), chess: s.scores.chess ?? '', psych101: s.scores.psych101 ?? '',
        time_to_know: ttk ? [ttk.K1, ttk.K5, ttk.K10, ttk.K20].join(', ') : '', eyebench: s.scores.eyebench_dyslexia ?? '',
        predictions: s.predictions_files, notes: s.notes,
      });
      // GitHub rejects very long links, so the two long fields are dropped from the link if needed.
      let trimmed = false;
      if (q.toString().length > 5500) { q.set('notes', ''); q.set('predictions', ''); trimmed = true; }
      $('ghlink').href = repoUrl() + '/issues/new?' + q.toString();
      $('json').textContent = JSON.stringify(s, null, 2);
      $('outmsg').textContent = 'The entry passes the checks. Open the GitHub issue to submit it: the form there is filled in for you. Tick the declarations again on GitHub (a link cannot tick them), attach your predictions files, and submit.'
        + (trimmed ? ' Your notes and predictions links were too long to carry in the link: paste them into the GitHub form yourself.' : '');
      $('out').hidden = false;
      $('out').focus({ preventScroll: true }); // keyboard and screen-reader users land on the result
      $('out').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      say($('outmsg').textContent);
    });
    $('copyjson').addEventListener('click', () => {
      const btn = $('copyjson');
      const done = msg => { btn.textContent = msg; say(msg === 'Copied' ? 'The entry was copied as JSON.' : 'The browser blocked the copy.'); setTimeout(() => { btn.textContent = 'Copy as JSON'; }, 1600); };
      (navigator.clipboard ? navigator.clipboard.writeText($('json').textContent) : Promise.reject()).then(() => done('Copied'), () => done('Copy was blocked'));
    });
  }

  /* ---------- start ---------- */
  setupForm();
  route();
  fetch('data/leaderboard.json', { cache: 'no-cache' })
    .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(data => {
      D = data;
      const repo = safeUrl(D.repo);
      $('ver').textContent = 'v' + D.version;
      $('footver').textContent = ' v' + D.version;
      $('updated').textContent = ` · version ${D.version} · updated ${longDate(D.updated)}`;
      if (repo) for (const a of document.querySelectorAll('a.repo')) a.href = repo;
      if (repo && /^[0-9a-f]{7,40}$/.test(D.commit || '')) $('build').innerHTML = ` · built from <a href="${esc(repo)}/commit/${esc(D.commit)}">${esc(D.commit.slice(0, 7))}</a>`;
      renderTracksPage();
      route();
    })
    .catch(() => {
      const fail = `<p class="fail">The results could not be loaded. The same data is in <code>leaderboard/entries.json</code> in the <a href="${REPO}">benchmark repository</a>.</p>`;
      $('board').innerHTML = fail;
      $('trackcards').innerHTML = fail;
    });
})();
