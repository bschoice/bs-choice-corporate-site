#!/usr/bin/env python3
"""Static and optional Chromium QA of a disposable static website copy.

No external navigation, submission or live publishing. Run outside production.
Exit 0: requested automatic checks pass; 1: issues; 2: execution incomplete.
"""
from argparse import ArgumentParser
from collections import Counter
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
from threading import Thread
from urllib.parse import urljoin, urlsplit, unquote
import json, sys, tempfile, re

WIDTHS = ((320,700),(375,812),(390,844),(430,932),(768,1024),(1440,900))
PROBE = Path(__file__).with_name('qa_probe.js').read_text(encoding='utf-8')
HOST = 'https://bs-choice.com'

class Doc(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids=[]; self.links=[]; self.errors=[]; self.warnings=[]; self.meta={}; self.h1=0; self.title=False; self.lang=False
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if a.get('id'): self.ids.append(a['id'])
        if tag=='a' and a.get('name'): self.ids.append(a['name'])
        if tag=='html': self.lang=bool(a.get('lang'))
        if tag=='h1': self.h1+=1
        if tag=='title': self.title=True
        if tag=='meta':
            key=(a.get('name') or a.get('property') or '').lower()
            if key: self.meta[key]=a.get('content','')
        if tag=='img' and 'alt' not in a: self.errors.append('img alt missing: '+str(a.get('src','')))
        for attr in ('href','src','poster'):
            if a.get(attr) and ((attr=='href' and tag in ('a','link')) or attr in ('src','poster')):
                if tag=='link' and 'canonical' in (a.get('rel') or '').lower().split(): continue
                self.links.append((tag,a[attr]))
        if tag in ('img','source') and a.get('srcset') and not a['srcset'].lstrip().startswith('data:'):
            for val in a['srcset'].split(','):
                fields=val.strip().split()
                if fields: self.links.append((tag,fields[0]))
    handle_startendtag=handle_starttag

def scan(root):
    root=root.resolve()
    pages={p.relative_to(root).as_posix():p for p in sorted(root.rglob('*.html')) if p.is_file() and not any(x.startswith('.') for x in p.relative_to(root).parts)}
    # Search Console verification files are machine-readable tokens, not content pages.
    skipped=[]
    for rel,path in list(pages.items()):
        if re.fullmatch(r'google[0-9a-fA-F]+\.html',rel) and path.read_text(encoding='utf-8').strip() == 'google-site-verification: '+rel:
            skipped.append(rel);del pages[rel]
    docs={}; errors=[]; warnings=[]; external=set()
    for rel,p in pages.items():
        d=Doc()
        try:d.feed(p.read_text(encoding='utf-8')); d.close()
        except Exception as e:errors.append(f'{rel}: parse error {e}'); continue
        docs[rel]=d
        errors.extend(f'{rel}: {msg}' for msg in d.errors)
        errors.extend(f'{rel}: duplicate id {key}' for key,n in Counter(d.ids).items() if n>1)
        if not d.title:errors.append(f'{rel}: title missing')
        if not d.lang:warnings.append(f'{rel}: html lang missing')
        for key in ('viewport','description'):
            if not d.meta.get(key): warnings.append(f'{rel}: meta {key} missing')
        if d.h1!=1:warnings.append(f'{rel}: h1 count {d.h1}')
    if not pages:errors.append('No HTML pages found')
    for rel,d in docs.items():
        for tag,value in d.links:
            try:
                u=urlsplit(urljoin(HOST+'/'+rel,value))
                if u.scheme not in ('http','https'):continue
                if u.netloc not in ('bs-choice.com','www.bs-choice.com'):
                    external.add(value);continue
                path=(root/unquote(u.path).lstrip('/')).resolve()
                if not path.is_relative_to(root):errors.append(f'{rel}: path outside root {value}');continue
                if path.is_dir() or u.path.endswith('/'):path=path/'index.html'
                if not path.is_file():errors.append(f'{rel}: missing local target {value}');continue
                target=path.relative_to(root).as_posix()
                if tag=='a' and u.fragment and target in docs and unquote(u.fragment) not in docs[target].ids:
                    errors.append(f'{rel}: missing anchor {value}')
            except ValueError as e:errors.append(f'{rel}: invalid URL {value}: {e}')
    return {'pages':list(pages),'errors':sorted(set(errors)),'warnings':sorted(set(warnings)),'external_links':sorted(external),'skipped_verification_files':skipped}

def browser_audit(root,out,paths,chromium,allow_google_fonts=False):
    from playwright.sync_api import sync_playwright
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(root)))
    Thread(target=server.serve_forever,daemon=True).start()
    origin=f'http://127.0.0.1:{server.server_port}'
    reports=[]
    try:
        with sync_playwright() as p:
            kwargs={'headless':True}
            if chromium:kwargs['executable_path']=chromium
            browser=p.chromium.launch(**kwargs)
            for path in paths:
                for w,h in WIDTHS:
                    context=browser.new_context(viewport={'width':w,'height':h},reduced_motion='reduce',service_workers='block')
                    issues=[]; blocked=[]
                    def route(r):
                        req=r.request
                        u=urlsplit(req.url)
                        fonts=allow_google_fonts and u.scheme=='https' and ((u.netloc=='fonts.googleapis.com' and u.path in ('/css','/css2') and req.resource_type=='stylesheet') or (u.netloc=='fonts.gstatic.com' and req.resource_type=='font'))
                        if req.method in ('GET','HEAD') and (req.url.startswith(origin+'/') or fonts):r.continue_()
                        elif req.url.startswith(('data:','blob:')):r.continue_()
                        else:blocked.append(req.url);r.abort()
                    context.route('**/*',route)
                    page=context.new_page()
                    page.on('pageerror',lambda err:issues.append(str(err)))
                    page.on('response',lambda resp:issues.append(f'HTTP {resp.status} {resp.url}') if resp.status>=400 and (resp.url.startswith(origin+'/') or (allow_google_fonts and urlsplit(resp.url).netloc in ('fonts.googleapis.com','fonts.gstatic.com'))) else None)
                    page.on('requestfailed',lambda req:issues.append(f'Request failed {req.url}: {req.failure}') if allow_google_fonts and urlsplit(req.url).netloc in ('fonts.googleapis.com','fonts.gstatic.com') else None)
                    page.goto(origin+'/'+path,wait_until='load',timeout=20000)
                    page.evaluate('Promise.race([document.fonts.ready,new Promise(r=>setTimeout(r,3000))])')
                    page.evaluate('async()=>{for(let y=0;y<document.documentElement.scrollHeight&&y<60000;y+=window.innerHeight){window.scrollTo(0,y);await new Promise(r=>requestAnimationFrame(r))}window.scrollTo(0,0)}')
                    metrics=page.evaluate('()=>{'+PROBE+';return qaProbe(document)}')
                    file=re.sub(r'[^a-zA-Z0-9_.-]','_',path)+'-'+str(w)+'.png'
                    page.screenshot(path=str(out/file),full_page=True,animations='disabled',timeout=20000)
                    reports.append({'page':path,'width':w,'height':h,'metrics':metrics,'js_http_errors':issues,'blocked_external':sorted(set(blocked)),'screenshot':file})
                    context.close()
            browser.close()
    finally:server.shutdown();server.server_close()
    return reports

def main():
    p=ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--browser',action='store_true');p.add_argument('--allow-google-fonts',action='store_true',help='Allow read-only Google Fonts CSS and font files; all other external requests blocked');p.add_argument('--chromium',help='Explicit local Chromium executable, only if installed');p.add_argument('--page',action='append',help='HTML path(s) relative to root; default all discovered pages');a=p.parse_args()
    root=a.root.resolve();out=a.out.resolve()
    if not root.is_dir() or out.is_relative_to(root):p.error('Use a site copy directory and report directory outside it')
    out.mkdir(parents=True,exist_ok=True)
    result={'static':scan(root),'browser_status':'not_requested','browser':[]}
    code=1 if result['static']['errors'] else 0
    if a.browser:
        try:
            paths=a.page or result['static']['pages']
            if any(path not in result['static']['pages'] for path in paths):raise ValueError('Unknown --page')
            result['browser']=browser_audit(root,out,paths,a.chromium,a.allow_google_fonts)
            result['browser_status']='completed'
            if any(x['metrics']['issues'] or x['js_http_errors'] for x in result['browser']):code=1
            if any(x['blocked_external'] for x in result['browser']):result['browser_status']='incomplete_external_resources_blocked';code=2 if code==0 else code
        except Exception as e:result['browser_status']='incomplete';result['browser_error']=str(e);code=2 if code==0 else code
    (out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'static_errors':len(result['static']['errors']),'static_warnings':len(result['static']['warnings']),'pages':len(result['static']['pages']),'browser_status':result['browser_status'],'browser_runs':len(result['browser']),'exit':code},ensure_ascii=False))
    return code

if __name__=='__main__':sys.exit(main())
