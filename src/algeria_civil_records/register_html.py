"""Self-contained, searchable HTML view of the register Markdown export."""
import html
import re
from pathlib import Path
import markdown
from .utils import atomic_text


def register_html(markdown_path):
    path=Path(markdown_path);text=path.read_text(encoding='utf-8')
    chunks=re.split(r'^<a id="((?:entry|page)-\d+)"></a>\s*$',text,flags=re.M)
    render=lambda value:markdown.markdown(value,extensions=['toc'],output_format='html')
    body=[render(chunks[0])]
    for i in range(1,len(chunks),2):
        anchor=chunks[i];content=chunks[i+1];kind='entries' if anchor.startswith('entry-') else 'pages'
        content,separator,tail=content.partition('\n\n## ')
        rendered=render(content)
        heading=re.match(r'\s*(<h3\b[^>]*>.*?</h3>)\s*',rendered,flags=re.S)
        if heading:
            rendered='<details><summary>'+heading[1]+'</summary><div class="reading">'+rendered[heading.end():]+'</div></details>'
        body.append(f'<article id="{anchor}" data-kind="{kind}">'+rendered+'</article>')
        if separator:body.append(render('## '+tail))
    title=next((line[2:].strip() for line in text.splitlines() if line.startswith('# ')), 'Unverified register transcription')
    template='''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>
:root{color-scheme:light;--ink:#242a31;--muted:#596470;--line:#dce1e4;--link:#175d8a;--paper:#fffefb}
*{box-sizing:border-box}body{margin:0;background:#f1f3f3;color:var(--ink);font:18px/1.7 Georgia,serif}
a{color:var(--link);text-underline-offset:3px;overflow-wrap:anywhere}header{position:sticky;top:0;z-index:2;background:#fffefbf5;border-bottom:1px solid var(--line);padding:12px 24px;font:14px/1.5 system-ui,sans-serif;backdrop-filter:blur(8px)}
.controls{max-width:1100px;margin:auto;display:flex;gap:12px;flex-wrap:wrap;align-items:center}.brand{font-weight:700;margin-right:auto}input{width:min(420px,100%);padding:9px 12px;border:1px solid #aeb9c0;border-radius:6px;font:inherit}select{padding:9px;border:1px solid #aeb9c0;border-radius:6px;background:white;font:inherit}#count{color:var(--muted)}
main{max-width:1000px;margin:32px auto;padding:32px 54px 60px;background:var(--paper);border:1px solid var(--line);border-radius:8px}h1,h2,h3{line-height:1.25;scroll-margin-top:110px}h1{font-size:2.3rem;margin-top:0}h2{font-size:1.8rem;margin-top:3rem}h3{font-size:1.35rem;margin:0 0 1.3rem}p{max-width:78ch;margin:1em 0}article{border-top:1px solid var(--line);padding:15px 0;scroll-margin-top:110px}summary{cursor:pointer;padding:8px 0}summary h3{display:inline;margin:0;font-size:1.15rem}summary:focus-visible{outline:2px solid var(--link);outline-offset:4px;border-radius:3px}.reading{padding:8px 0 10px 22px}article p:has(a),code{font-family:system-ui,sans-serif;font-size:.83em}code{overflow-wrap:anywhere;color:var(--muted)}[hidden]{display:none!important}footer{font:14px system-ui,sans-serif;color:var(--muted);margin-top:40px}noscript{font:14px system-ui,sans-serif}
@media(max-width:650px){body{font-size:17px}main{margin:0;padding:26px 20px;border:0;border-radius:0}header{padding:10px 16px}h1{font-size:1.8rem}input{flex:1;min-width:160px}.brand{width:100%}}
@media print{header{display:none}body{background:white;font-size:11pt}main{border:0;margin:0;padding:0;max-width:none}article{break-before:auto}h2,h3{break-after:avoid}a{color:inherit}article[hidden]{display:block!important}}
</style></head><body>
<header><div class="controls"><span class="brand">__BRAND__</span><label for="search">Search</label><input id="search" type="search" placeholder="Name, text or scan filename…"><label for="scope">Show</label><select id="scope"><option value="all">Entries and pages</option><option value="entries">Entry drafts</option><option value="pages">Page readings</option></select><span id="count" role="status" aria-live="polite"></span><a href="register.md">Markdown</a></div></header>
<main><noscript>Search requires JavaScript. Click an entry or page title to expand its reading.</noscript>__BODY__<footer>Local reading copy. Source scans and raw OCR remain separate; this file does not publish verified acts.</footer></main>
<script>
const input=document.querySelector('#search'),scope=document.querySelector('#scope'),count=document.querySelector('#count');
const fold=value=>value.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLocaleLowerCase();
const articles=Array.from(document.querySelectorAll('article')).map(element=>({element,text:fold(element.textContent)}));
function filter(){const query=fold(input.value.trim());let shown=0;for(const {element,text} of articles){element.hidden=!(scope.value==='all'||element.dataset.kind===scope.value)||!text.includes(query);if(!element.hidden)shown++;}count.textContent=shown+' / '+articles.length+' sections';}
input.addEventListener('input',filter);scope.addEventListener('change',filter);
function revealAnchor(){const target=document.getElementById(decodeURIComponent(location.hash.slice(1)));const article=target?.closest('article');if(article){if(article.hidden){input.value='';scope.value='all';filter();}const details=article.querySelector('details');if(details)details.open=true;target.scrollIntoView();}}
let printState=[];
window.addEventListener('beforeprint',()=>{printState=articles.map(({element})=>{const details=element.querySelector('details');const open=details?.open;if(details)details.open=true;return {details,open};});});
window.addEventListener('afterprint',()=>{for(const {details,open} of printState)if(details)details.open=open;});
window.addEventListener('hashchange',revealAnchor);filter();revealAnchor();
</script></body></html>'''
    target=path.with_suffix('.html')
    atomic_text(target,template.replace('__TITLE__',html.escape(title)).replace('__BODY__','\n'.join(body)).replace('__BRAND__',html.escape(title)+' · Unverified'))
    return target
