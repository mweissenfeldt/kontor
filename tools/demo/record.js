// Records the README screenshots (SHOTS=1) or the feature video from the demo household.
//
// Prerequisites (see README, "Screenshots und Video neu aufnehmen"):
//   1. empty database, migrations applied, then: cd backend && uv run python ../tools/demo/seed_demo.py
//   2. API on :8010 and frontend on :5180 running
//   3. cd tools/demo && SHOTS=1 node record.js   (screenshots to docs/screenshots/)
//      cd tools/demo && node record.js           (video to tools/demo/video/*.webm)
// Then convert the video with ffmpeg, see make-media.sh.
const { chromium } = require('playwright');
const path = require('path');
const totp = require('./totp');

const HERE = __dirname;
const BASE = process.env.KONTOR_URL || 'http://localhost:5180';
const SHOTS = !!process.env.SHOTS;
const SECRET = 'KONTORDEMOKONTORDEMOKONTORDEMO23';
const SHOT_DIR = path.join(HERE, '../../docs/screenshots');

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({
    viewport: SHOTS ? { width: 1280, height: 800 } : { width: 1280, height: 720 },
    deviceScaleFactor: SHOTS ? 2 : 1,
    locale: 'de-DE',
    timezoneId: 'Europe/Berlin',
    ...(SHOTS ? {} : { recordVideo: { dir: path.join(HERE, 'video'), size: { width: 1280, height: 720 } } }),
  });
  if (!SHOTS) await ctx.addInitScript(() => { window.__VIDEO = true; });
  await ctx.addInitScript({ path: path.join(HERE, 'overlay.js') });
  const p = await ctx.newPage();
  p.setDefaultTimeout(8000);
  p.on('pageerror', e => console.log('ERR', e.message));

  const W = ms => p.waitForTimeout(SHOTS ? Math.min(ms, 400) : ms);
  const cap = (t, s) => (SHOTS ? null : p.evaluate(([t, s]) => window.__caption(t, s), [t, s || '']));
  const card = h => (SHOTS ? null : p.evaluate(h => window.__card(h), h));
  let cx = 640, cy = 400;
  async function moveTo(loc) {
    const box = await loc.boundingBox();
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    if (!SHOTS) {
      const steps = 18;
      for (let i = 1; i <= steps; i++) {
        const t = i / steps, e = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
        await p.mouse.move(cx + (x - cx) * e, cy + (y - cy) * e);
        await p.waitForTimeout(16);
      }
    }
    cx = x; cy = y;
  }
  async function click(loc) { await moveTo(loc); await W(150); await loc.click(); }
  async function type(loc, text) { await click(loc); await loc.pressSequentially(text, { delay: SHOTS ? 0 : 45 }); }
  async function scroll(dy, steps = 12) {
    for (let i = 0; i < steps; i++) { await p.mouse.wheel(0, dy / steps); await p.waitForTimeout(SHOTS ? 0 : 35); }
  }
  async function snap(name, opts = {}) {
    if (!SHOTS) return;
    await p.mouse.move(1279, 799);
    await p.waitForTimeout(500);
    await p.screenshot({ path: path.join(SHOT_DIR, name + '.png'), ...opts });
    console.log('shot', name);
  }
  async function go(url) {
    await p.goto(BASE + url);
    await p.waitForLoadState('networkidle');
    await W(400);
  }
  const nav = name => p.locator('nav, aside').getByRole('link', { name, exact: true }).first();

  // --- login with second factor
  await go('/');
  await card('<div class="tag">Selbst gehostet · Open Source</div><h1>Kontor</h1><p>Alle Verträge des Haushalts an einem Ort: Kosten, Kündigungsfristen und der nächste nötige Schritt.</p><p style="font-size:17px;color:#9fd3d3">Demo mit erfundenen Daten</p>');
  await W(3200);
  await card('');
  await snap('01-anmeldung');
  await cap('Anmeldung mit Passwort und Pflicht-Zweitfaktor', 'Passkey, Authenticator-App oder Wiederherstellungscode');
  await type(p.locator('input[type=email]'), 'demo@example.org');
  await type(p.locator('input[type=password]'), 'demo-passwort-kontor');
  await click(p.getByRole('button', { name: 'Weiter' }));
  await W(900);
  await type(p.locator('input').first(), totp(SECRET));
  await click(p.getByRole('button', { name: 'Bestätigen' }));
  await p.waitForLoadState('networkidle');
  const hideWelcome = p.getByRole('button', { name: 'Nicht mehr anzeigen' });
  await hideWelcome.click({ timeout: 4000 }).catch(() => {});
  await cap('');
  await W(600);

  // --- overview
  await cap('Die Übersicht zeigt, was jetzt ansteht', 'Ampel nach letztem Kündigungstag, Kosten pro Monat und Jahr');
  await snap('02-uebersicht');
  await W(3000);
  await scroll(520);
  await cap('Sparhinweise aus den eigenen Daten', 'Preiserhöhungen, ungenutzte Abos, doppelte Versicherungen');
  await W(3200);
  await scroll(-520, 6);

  // --- contracts list
  await click(nav('Verträge'));
  await p.waitForLoadState('networkidle');
  await cap('Alle Verträge mit Kosten und Kündigungstag', 'filtern, gruppieren, Ansichten speichern');
  await snap('03-vertraege');
  await W(2200);
  await click(p.getByText('Fristen bald').first());
  await W(1800);

  // --- contract page
  await click(p.getByText('Kfz-Versicherung Kombi').first());
  await p.waitForLoadState('networkidle');
  await cap('Jeder Vertrag mit Frist nach BGB und nächstem Schritt', 'Laufzeitende, letzter Kündigungstag, Kosten bei Verlängerung');
  await snap('04-vertrag');
  await W(3200);
  await click(p.getByRole('button', { name: 'Später entscheiden' }));
  await W(900);
  await type(p.getByLabel(/Begründung/).first(), 'Angebot der Konkurrenz abwarten');
  await click(p.getByRole('button', { name: 'Später entscheiden festhalten' }));
  await cap('Entscheidungen festhalten', 'Behalten, kündigen oder später, mit Wiedervorlage für den ganzen Haushalt');
  await W(2600);
  await click(p.getByRole('tab', { name: /Preise/ }).or(p.getByRole('button', { name: /^Preise/ })).first());
  await cap('Preisverlauf mit Beitragserhöhungen');
  await W(2400);

  // --- deadlines
  await click(nav('Termine'));
  await p.waitForLoadState('networkidle');
  await cap('Termine nach Monat', 'Erinnerungen landen zusätzlich als Aufgabe im Kalender (CalDAV)');
  await snap('05-termine');
  await W(3000);

  // --- costs
  await click(nav('Kosten'));
  await p.waitForLoadState('networkidle');
  await cap('Zahlungen der nächsten zwölf Monate', 'Monat anklicken zeigt, was abgebucht wird');
  await snap('06-kosten');
  await W(2000);
  await click(p.getByText('Jun', { exact: true }).first()).catch(() => {});
  await W(2600);

  // --- consumption
  await click(nav('Verbrauch'));
  await p.waitForLoadState('networkidle');
  await cap('Zählerstände und Hochrechnung', 'Droht eine Nachzahlung oder gibt es Guthaben?');
  await snap('07-verbrauch');
  await W(3200);

  // --- tax
  await click(nav('Steuern'));
  await p.waitForLoadState('networkidle');
  await cap('Steuer-Übersicht je Jahr', 'sortiert nach Anlage der Steuererklärung');
  await snap('08-steuern');
  await W(2800);

  // --- help
  await click(nav('Hilfe'));
  await p.waitForLoadState('networkidle');
  await cap('Eingebaute Hilfe in einfacher Sprache', 'für alle im Haushalt, ohne Technikwissen');
  await snap('09-hilfe');
  await W(2600);

  await cap('');
  await card('<h1>Kontor</h1><p>FastAPI · React · PostgreSQL · selbst gehostet</p><p style="font-size:18px;color:#9fd3d3">Entwickelt von Marco Weissenfeldt mit Claude (Anthropic)</p>');
  await W(3200);

  await ctx.close();
  await browser.close();
})();
