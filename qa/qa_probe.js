/* The same read-only DOM probe is used by Playwright and the browser dashboard. */
function qaProbe(doc) {
  const w=doc.documentElement.clientWidth, win=doc.defaultView;
  const issues=[], warnings=[];
  const add=(list,code,detail)=>{if(!list.some(x=>x.code===code&&x.detail===detail))list.push({code,detail})};
  const els=s=>Array.from(doc.querySelectorAll(s));
  const visible=e=>e.getClientRects().length&&win.getComputedStyle(e).visibility!=='hidden';
  const label=e=>e.id?'#'+e.id:(e.localName+' '+(e.textContent||'').trim().slice(0,35));
  const excess=doc.documentElement.scrollWidth-w;
  if(excess>2)add(issues,'overflow',excess+'px');
  if(!doc.body||(!doc.body.innerText.trim()&&!els('img,video,canvas,svg').length))add(issues,'empty','本文がありません');
  const ids=new Set();
  for(const e of els('[id]')){if(e.id&&ids.has(e.id))add(issues,'duplicate-id',e.id);ids.add(e.id)}
  for(const e of els('a[href^="#"]')){
    const raw=e.getAttribute('href').slice(1); if(!raw)continue;
    let target;try{target=decodeURIComponent(raw)}catch{add(issues,'invalid-fragment',raw);continue}
    if(!doc.getElementById(target)&&!els('a[name]').some(a=>a.name===target))add(issues,'broken-anchor',raw);
  }
  for(const e of els('img')){
    if(!e.hasAttribute('alt'))add(issues,'missing-alt',e.getAttribute('src')||'(srcなし)');
    if(visible(e)&&e.complete&&!e.naturalWidth)add(issues,'image-failed',e.getAttribute('src')||'(srcなし)');
  }
  for(const e of els('h1,h2,h3,p,button,a,input,textarea,select').filter(visible)){
    const r=e.getBoundingClientRect(),st=win.getComputedStyle(e);
    if((r.right>w+2||r.left< -2)&&!e.closest('[inert],[aria-hidden="true"]'))add(warnings,'outside',label(e));
    if(e.clientWidth&&e.scrollWidth>e.clientWidth+2&&['clip','hidden'].includes(st.overflowX))add(warnings,'clipped',label(e));
    if(e.matches('button,a')&&!e.textContent.trim()&&!e.getAttribute('aria-label')&&!e.getAttribute('aria-labelledby')&&!e.getAttribute('title')&&!e.querySelector('img[alt]:not([alt=""])'))add(warnings,'unnamed-control',label(e));
    if(w<=430&&e.matches('input,select,textarea')&&parseFloat(st.fontSize)<16)add(warnings,'small-input-font',label(e));
  }
  return {width:w,scrollWidth:doc.documentElement.scrollWidth,issues,warnings};
}
