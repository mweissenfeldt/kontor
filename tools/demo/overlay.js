// Overlay for the video: captions, title cards and a visible mouse pointer.
(() => {
  if (!window.__VIDEO) return;
  const css = `
  #__cap{pointer-events:none;position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:99999;max-width:80%;
    background:rgba(16,32,36,.92);color:#fff;font:600 21px/1.35 Inter,-apple-system,Segoe UI,Roboto,sans-serif;padding:12px 22px;border-radius:14px;
    box-shadow:0 8px 30px rgba(0,0,0,.35);text-align:center;opacity:0;transition:opacity .35s}
  #__cap.show{opacity:1} #__cap small{display:block;font-weight:400;font-size:15px;color:#c9dcdc;margin-top:3px}
  #__card{position:fixed;inset:0;z-index:100000;background:radial-gradient(circle at 30% 20%,#13595e,#0b2a2d 70%);color:#fff;
    display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;font-family:Inter,-apple-system,Segoe UI,Roboto,sans-serif;
    opacity:0;pointer-events:none;transition:opacity .5s;padding:40px}
  #__card.show{opacity:1}
  #__card h1{font-size:56px;margin:.2em 0} #__card p{font-size:23px;color:#d3e4e4;margin:.3em 0;max-width:900px;line-height:1.4}
  #__card .tag{font-size:16px;color:#9fd3d3;letter-spacing:.08em;text-transform:uppercase}
  #__cur{position:fixed;z-index:100001;left:0;top:0;width:26px;height:26px;pointer-events:none}
  #__cur svg{filter:drop-shadow(0 2px 3px rgba(0,0,0,.5))}
  .__ripple{position:fixed;z-index:100000;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;border:3px solid #f2b134;
    pointer-events:none;animation:__rp .5s ease-out forwards}
  @keyframes __rp{from{transform:scale(.3);opacity:1}to{transform:scale(1.3);opacity:0}}`;
  addEventListener('DOMContentLoaded', () => {
    const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
    const cap = document.createElement('div'); cap.id = '__cap'; document.body.appendChild(cap);
    const card = document.createElement('div'); card.id = '__card'; document.body.appendChild(card);
    const cur = document.createElement('div'); cur.id = '__cur';
    cur.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.6-7.9L21 10.5z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.body.appendChild(cur);
    const place = (x, y) => { window.__curPos = { x, y }; cur.style.transform = `translate(${x - 3}px,${y - 2}px)`; };
    const pos = window.__curPos || { x: 640, y: 400 }; place(pos.x, pos.y);
    addEventListener('mousemove', e => place(e.clientX, e.clientY), true);
    addEventListener('mousedown', e => {
      const r = document.createElement('div'); r.className = '__ripple';
      r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.body.appendChild(r); setTimeout(() => r.remove(), 600);
    }, true);
    window.__caption = (t, sub) => { if (!t) { cap.classList.remove('show'); return; } cap.innerHTML = t + (sub ? `<small>${sub}</small>` : ''); cap.classList.add('show'); };
    window.__card = html => { if (!html) { card.classList.remove('show'); return; } card.innerHTML = html; card.classList.add('show'); };
  });
})();
