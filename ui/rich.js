'use strict';
// A restricted document tree is stored in SQLite. Media are referenced by key, never by file path.
let richBusy=false,savedRange=null;
const accents={jade:'#087760',blue:'#245cb1',amber:'#ae511b',ink:'#283240'};
const richTags=new Set('p div section h1 h2 h3 h4 h5 h6 li ul ol blockquote pre figure figcaption table thead tbody tfoot tr td th hr span strong b em i u s a br img small sup sub code mark'.split(' '));
const skipTags=new Set('head title script style noscript link meta iframe embed object video audio canvas svg math noscript textarea button input select form template'.split(' '));
const richStyle=new Set('color background-color font-size font-weight font-style font-family text-align line-height text-decoration letter-spacing text-indent white-space vertical-align word-break word-spacing border border-top border-bottom border-left border-right border-color border-width border-style border-radius margin margin-left margin-right margin-bottom margin-top padding padding-left padding-right padding-top padding-bottom max-width width min-width height display list-style-type opacity'.split(' '));
for(let side of ['top','bottom','left','right'])for(let attr of ['style','width','color'])richStyle.add('border-'+side+'-'+attr);
for(let x of ['top','bottom'])for(let y of ['left','right'])richStyle.add('border-'+x+'-'+y+'-radius');
function safeStyles(styles){
 let out={};
 for(let [k,v] of Object.entries(styles||{})){
  if(!richStyle.has(k)||typeof v!=='string'||v.length>220||!/^[a-zA-Z0-9\u3400-\u9fff_\-.,#%() '"\t/]+$/.test(v)||/url|expression|behavior|javascript|@import|var\(|image-set|file:|\/\//i.test(v))continue;
  if(k==='display'&&!['block','inline','inline-block','table','table-cell','list-item'].includes(v))continue;
  if(['width','height','min-width','max-width'].includes(k)&&/px$/i.test(v)&&parseFloat(v)>900)continue;
  out[k]=v
 }
 return out
}
const articleEsc=s=>esc(s).replace(/\r?\n/g,'<br>');
const lettersToDoc=s=>s?s.replace(/\r\n?/g,'\n').split('\n').map(t=>({tag:'p',children:t?[t]:[{tag:'br'}]})):[];
const articleText=doc=>(doc||[]).map(n=>typeof n==='string'?n:n.tag==='br'?'\n':n.tag==='img'?'':articleText(n.children)+(/^(p|div|section|h[1-6]|li|ul|ol|blockquote|pre|figure|figcaption|table|tr|td|th|hr)$/.test(n.tag)?'\n':'')).join('');
const richSrc=f=>f?.token?f.src:(assets[f?.sha]&&!assets[f.sha].missing?mediaUrl(assets[f.sha].rel):'');
function displayDoc(doc,files,editable=false){
 const show=n=>{
  if(typeof n==='string')return esc(n);
  if(!richTags.has(n.tag))return '';
  let style=Object.entries(safeStyles(n.style)).map(([k,v])=>k+':'+v).join(';');
  let attr=style?' style="'+esc(style)+'"':'';
  if(n.tag==='img'){
   let f=files.find(f=>fkey(f)===n.ref),src=richSrc(f);
   return `<img draggable="false" data-lc="${esc(n.ref)}" alt="${esc(n.alt||'')}" src="${esc(src)}"${attr}>`
  }
  if(n.tag==='br'||n.tag==='hr')return '<'+n.tag+attr+'>';
  if(n.tag==='a'&&n.href)attr+=' data-href="'+esc(n.href)+'"';
  return '<'+n.tag+attr+'>'+(n.children||[]).map(show).join('')+'</'+n.tag+'>'
 };
 return (doc||[]).map(show).join('')
}
function documentNodes(parent,depth=0){
 if(depth>51)throw Error('文章层级过深。可先粘贴纯文字，再使用上方的排版工具。');
 let result=[];
 for(let el of parent.childNodes){
  if(el.nodeType===3){let t=el.textContent.replace(/\u00a0/g,' ').replace(/[\u200b\ufeff]/g,'');if(t)result.push(t);continue}
  if(el.nodeType!==1)continue;
  let tag=el.tagName.toLowerCase();
  if(skipTags.has(tag))continue;
  let style={};
  if(el.style)for(let k of Array.from(el.style))style[k]=el.style.getPropertyValue(k);
  if(tag==='font'){if(el.getAttribute('color'))style.color=el.getAttribute('color');tag='span'}
  if(tag==='center'){tag='div';style['text-align']='center'}
  if(tag==='article')tag='section';
  if(!richTags.has(tag)){result.push(...documentNodes(el,depth+1));continue}
  let n={tag};style=safeStyles(style);
  if(Object.keys(style).length)n.style=style;
  if(tag==='img'){
   let key=el.dataset.lc;
   if(!key||!draft.files.some(f=>fkey(f)===key&&f.role!=='视频'))continue;
   n.ref=key;if(el.alt?.trim())n.alt=el.alt.trim().slice(0,240)
  }else if(!['br','hr'].includes(tag)){
   if(tag==='a'){
     let href=el.dataset.href||el.getAttribute('href')||'';
     if(/^https?:\/\/[^\s<>"\\]+$/i.test(href)){try{let u=new URL(href);if(!u.username&&!u.password)n.href=u.href}catch{}}
   }
   n.children=documentNodes(el,depth+1)
  }
  result.push(n)
 }
 return result
}
function pullDoc(){
 let el=$('#article-edit');if(!el)return;
 draft.doc=documentNodes(el);draft.body=articleText(draft.doc).replace(/^\n+|\n+$/g,'');
 $('#article-count').textContent=Array.from(draft.body.replace(/\s+/g,'')).length+' 字 · '+$$('img[data-lc]',el).length+' 张正文图片'
}
function richTools(){
 const cmd=(action,i,title)=>ico('format',i,title,action);
 let styles=['jade','blue','amber','ink'];
 return `<div class="row mb wrap"><div class="line"><h3>文章内容</h3><small id="article-count"></small></div><div class="line tight">${B('text','file-text','读入文本','link sm')}${B('richCopy','copy','复制公众号排版','primary sm')}</div></div>
 <div id="rich-shell">
 <div class="rtbar" id="rtbar">
 ${cmd('undo','undo-2','撤销')}${cmd('redo','redo-2','重做')}<i></i>${cmd('p','pilcrow','正文')}${cmd('h2','heading-2','小标题')}${cmd('bold','bold','加粗')}${cmd('italic','italic','斜体')}${cmd('underline','underline','下划线')}${cmd('accent','paintbrush','使用主题色')}<i></i>
 ${cmd('justifyLeft','align-left','左对齐')}${cmd('justifyCenter','align-center','居中')}${cmd('justifyRight','align-right','右对齐')}${cmd('insertUnorderedList','list','项目符号')}${cmd('insertOrderedList','list-ordered','编号')}${cmd('blockquote','quote','引用')}${cmd('clear','eraser','清除文字格式')}
 </div>
 <div class="row rtbits wrap"><div class="line tight wrap">${B('addFiles','image-plus','插图','basic sm','配图')}${B('addFiles','sticker','UI 素材','basic sm','界面素材')}${B('reuse','images','从库中插图','basic sm','配图')}${B('snippets','component','排版组件','basic sm')}</div>
 <div id="accentTools" class="line tiny">${styles.map((k,i)=>`<button type="button" class="dot ${k===draft.theme?'on':''}" data-a="theme" data-v="${k}" style="--dot:${accents[k]}" title="${['青绿','海蓝','陶橙','墨黑'][i]}"></button>`).join('')}</div></div>
 <div id="samples" hidden class="snippetTray">${['小标题','导语卡','重点提示','分隔线','文末卡'].map((t,i)=>B('snippet','',t,'sm',String(i))).join('')}</div>
 <div id="article-edit" class="paper" contenteditable="true" spellcheck="false" role="textbox" aria-multiline="true" aria-label="文章内容" style="--accent:${accents[draft.theme]}" data-placeholder="输入或粘贴文章，可在光标处插入图片、UI 素材和排版组件。">${displayDoc(draft.doc,draft.files,true)}</div>
 </div><div class="row mt8 wrap"><small>支持粘贴富文本和截图，封面不会自动插入正文。</small><div class="line tight">${B('flushCopy','copy','纯文字','link sm','body')}${B('readArticle','smartphone','预览','link sm')}</div></div>`
}
function saveCaret(){
 let editor=$('#article-edit'),sel=window.getSelection();
 if(!editor||!sel.rangeCount)return;
 let r=sel.getRangeAt(0);
 if(editor.contains(r.commonAncestorContainer))savedRange=r.cloneRange()
}
function restoreCaret(){
 let editor=$('#article-edit');if(!editor)return;
 editor.focus({preventScroll:true});
 let sel=getSelection(),r=savedRange;
 if(!r||!editor.contains(r.commonAncestorContainer)){r=document.createRange();r.selectNodeContents(editor);r.collapse(false)}
 sel.removeAllRanges();sel.addRange(r)
}
// Inserting a section with the browser's native HTML command can merge the first
// heading into a previous paragraph. Split the range at the editor root instead.
let undoDoc=[],redoDoc=[],typingAt=0;
function takeArticle(){
 const e=$('#article-edit');
 return {doc:documentNodes(e),theme:draft.theme,scroll:e.scrollTop}
}
function keepUndo(group=false){
 let now=Date.now();
 if(!group||now-typingAt>700){
   let state=takeArticle();
   const serialized=JSON.stringify(state.doc);
   if(!undoDoc.length||serialized!==JSON.stringify(undoDoc.at(-1).doc)||state.theme!==undoDoc.at(-1).theme){
     state.weight=serialized.length;undoDoc.push(state);
     let remaining=16*1024*1024;
     for(let i=undoDoc.length-1;i>=0;i--){
       remaining-=undoDoc[i].weight??(undoDoc[i].weight=JSON.stringify(undoDoc[i].doc).length);
       if(remaining<0||undoDoc.length-i>55){undoDoc.splice(0,i+1);break}
     }
   }
 }
 typingAt=group?now:0;redoDoc=[]
}
function resetHistory(){undoDoc=[];redoDoc=[];typingAt=0}
function restoreHistory(redo){
 const from=redo?redoDoc:undoDoc,to=redo?undoDoc:redoDoc;
 if(!from.length)return;
 to.push(takeArticle());let state=from.pop(),el=$('#article-edit');
 draft.theme=state.theme;el.style.setProperty('--accent',accents[state.theme]);
 for(let b of $$('#accentTools button'))b.classList.toggle('on',b.dataset.v===state.theme);
 el.innerHTML=displayDoc(state.doc,draft.files,true);
 el.scrollTop=state.scroll;typingAt=0;savedRange=null;pullDoc();chg()
}
function insertMarkup(html,asBlock=false){
 restoreCaret();keepUndo();
 let editor=$('#article-edit'),sel=getSelection(),r=sel.getRangeAt(0);
 let template=document.createElement('template');template.innerHTML=html;
 const fragment=template.content;
 if(!fragment.childNodes.length)return;
 const last=fragment.lastChild;
 const block=asBlock||Array.from(fragment.children).some(el=>/^(P|IMG|H[1-6]|DIV|SECTION|TABLE|FIGURE|UL|OL|HR|BLOCKQUOTE|PRE)$/.test(el.tagName));
 r.deleteContents();r.collapse(true);
 if(block){
   const atRoot=r.startContainer===editor;
   let rest=document.createRange();rest.setStart(r.startContainer,r.startOffset);rest.setEnd(editor,editor.childNodes.length);
   const tail=rest.extractContents();
   const hasBulk=n=>n&&(n.textContent.trim()||n.tagName==='IMG'||n.tagName==='HR'||n.querySelector?.('img,hr,table'));
   if(!atRoot){
     if(editor.lastChild&&!hasBulk(editor.lastChild))editor.lastChild.remove();
     if(tail.firstChild&&!hasBulk(tail.firstChild))tail.firstChild.remove()
   }
   editor.append(fragment);
   if(last.nodeType===1&&!['IMG','HR'].includes(last.tagName)){
     r.selectNodeContents(last);
     if(last.childNodes.length===1&&last.firstChild.tagName==='BR')r.collapse(true);
     else r.collapse(false)
   }else{r.setStartAfter(last);r.collapse(true)}
   editor.append(tail)
 }else{r.insertNode(fragment);r.setStartAfter(last);r.collapse(true)}
 sel.removeAllRanges();sel.addRange(r);saveCaret();pullDoc();chg();
 if(last.nodeType===1)last.scrollIntoView({block:'nearest'})
}
function insertMedia(files){
 if(!files.length)return;
 const doc=files.map(f=>({tag:'p',children:[{tag:'img',ref:fkey(f),style:{width:f.role==='界面素材'?'50%':'100%'}}]}));
 insertMarkup(displayDoc(doc,draft.files,true)+'<p><br></p>',true)
}
function removeDocMedia(key){
 let el=$('#article-edit');if(!el)return;
 for(let img of $$('img[data-lc]',el))if(img.dataset.lc===key)img.remove();
 pullDoc();savedRange=null;resetHistory()
}
async function storeBitmap(uri){
 if(!/^data:image\/(png|gif|jpe?g|bmp|webp|avif);base64,/i.test(uri))throw Error('请使用 JPG、PNG、GIF 或 WebP 等常用图片。');
 let item=await call('pasteImage',{data:uri.split(',')[1]},'正在处理剪贴板图片');
 draft.files.push(item);return item
}
function toUri(file){
 return new Promise((resolve,reject)=>{let reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(Error('图片读取失败'));reader.readAsDataURL(file)})
}
async function richPaste(e){
 e.preventDefault();if(richBusy)return;saveCaret();
 const dt=e.clipboardData,html=dt.getData('text/html'),plain=dt.getData('text/plain'),files=Array.from(dt.files||[]).filter(f=>f.type.startsWith('image/'));
 richBusy=true;let old=draft.files.length,skipped=0;
 try{
  if(html){
   let template=document.createElement('template');template.innerHTML=html;
   const images=$$('img',template.content);
   for(let img of images){
     let src=img.getAttribute('src')||'';
     if(img.dataset.lc&&draft.files.some(f=>fkey(f)===img.dataset.lc))continue;
     try{
       let file;
       if(/^data:image\//i.test(src)){
          try{file=await storeBitmap(src)}catch(error){if(!files.length)throw error}
       }
       if(!file&&files.length)file=await storeBitmap(await toUri(files.shift()));
       if(!file)throw Error('外链');
       img.dataset.lc=file.token;img.removeAttribute('src')
     }catch{skipped++;img.replaceWith(document.createTextNode('〔此处图片需本地补入〕'))}
   }
   // Many clipboard providers include an extra bitmap for the same HTML.
   if(images.length)files.length=0;
   let doc=documentNodes(template.content);
   if(doc.length)insertMarkup(displayDoc(doc,draft.files,true));
   else if(plain)insertMarkup(articleEsc(plain));
  }else if(plain&&!files.length)insertMarkup(articleEsc(plain));
  if(files.length){
    let pasted=[];for(let f of files)pasted.push(await storeBitmap(await toUri(f)));insertMedia(pasted)
  }
  if(draft.files.length!==old)fileList();
  if(skipped)message('部分图片需要重新插入',`有 ${skipped} 张图片仅含外部链接或格式不支持。立传已保留位置提示，请用本地图片替换。`)
 }catch(error){fileList();err(error)}
 finally{richBusy=false}
}
function bindArticle(){
 savedRange=null;resetHistory();let el=$('#article-edit');
 el.addEventListener('beforeinput',e=>{
   if(e.inputType==='historyUndo'||e.inputType==='historyRedo'){e.preventDefault();restoreHistory(e.inputType==='historyRedo');return}
   keepUndo(['insertText','insertCompositionText','deleteContentBackward','deleteContentForward'].includes(e.inputType))
 });
 el.addEventListener('keydown',e=>{
   if(e.isComposing||!e.ctrlKey||!['z','y'].includes(e.key.toLowerCase()))return;
   e.preventDefault();restoreHistory(e.key.toLowerCase()==='y'||e.shiftKey)
 });
 el.addEventListener('input',()=>{saveCaret();pullDoc();chg()});
 for(let name of ['keyup','mouseup','focusout'])el.addEventListener(name,saveCaret);
 el.addEventListener('paste',richPaste);
 el.addEventListener('drop',e=>e.preventDefault());
 el.addEventListener('click',e=>{if(e.target.tagName==='IMG')imageControls(e.target)});
 $('#rich-shell').addEventListener('mousedown',e=>{if(e.target.closest('button')){saveCaret();e.preventDefault()}});
 pullDoc()
}
function imageControls(img){
 let f=draft.files.find(a=>fkey(a)===img.dataset.lc);if(!f)return;
 let d=modal('正文图片',`<div class="rtPic"><img src="${esc(richSrc(f))}" alt=""></div><p class="sub break mt8">${esc(f.name)}</p>
 <div class="row mt"><h4>显示宽度</h4><div class="line tight">${[25,50,75,100].map(n=>`<button type="button" data-size="${n}" class="sm ${img.style.width===n+'%'?'primary':''}">${n}%</button>`).join('')}</div></div>`,
 `${B('copyImage','copy','复制图片','',fkey(f))}<div class="gap"></div><button id="dropInline" class="basic danger">从正文移除</button>${B('close','','完成','primary')}`,510);
 for(let b of $$('[data-size]',d))b.onclick=()=>{keepUndo();img.style.width=b.dataset.size+'%';pullDoc();chg();close(d)};
 $('#dropInline').onclick=()=>{keepUndo();img.remove();savedRange=null;pullDoc();chg();close(d)}
}
function readArticle(w,live){
 if(live)pullDoc();
 const d=modal('公众号排版预览',`<div class="paper readPaper" style="--accent:${accents[w.theme]}"><h1 class="articleHeading">${esc(w.title||'未填写标题')}</h1>${displayDoc(w.doc,w.files)}</div>`,`<span class="gap sub">仅复制正文，标题可单独复制。</span>${B('richCopy','copy','复制公众号排版','primary',live?'':w.id)}`,510,'panelgroup','article-preview')
}
Object.assign(A,{
 format:action=>{
  if(['undo','redo'].includes(action))return restoreHistory(action==='redo');
  restoreCaret();keepUndo();
  if(['p','h2','blockquote'].includes(action))document.execCommand('formatBlock',false,action);
  else if(action==='accent')document.execCommand('foreColor',false,accents[draft.theme]);
  else if(action==='clear'){document.execCommand('removeFormat');document.execCommand('formatBlock',false,'p')}
  else document.execCommand(action,false,null);
  saveCaret();pullDoc();chg()
 },
 snippets:()=>{$('#samples').hidden=!$('#samples').hidden},
 theme:k=>{keepUndo();draft.theme=k;$('#article-edit').style.setProperty('--accent',accents[k]);for(let b of $$('#accentTools button'))b.classList.toggle('on',b.dataset.v===k);chg()},
 snippet:i=>{
  let c=accents[draft.theme];
  let cards=[
    '<h2>在这里填写小标题</h2>',
    `<section style="margin:18px 0;padding:18px 20px;border:1px solid ${c};border-radius:10px"><strong style="color:${c};font-size:14px">导语</strong><div style="font-size:16px;margin-top:8px">在这里输入文章导语。</div></section>`,
    `<section style="margin:18px 0;padding:16px 18px;background-color:#f2f6f5;border-left:4px solid ${c};border-radius:4px"><strong style="color:${c}">重点提示</strong><div style="margin-top:6px">在这里输入需要强调的内容。</div></section>`,
    `<p style="text-align:center;letter-spacing:10px;font-weight:bold;color:${c};margin:20px 0">◆　◆　◆</p>`,
    `<section style="text-align:center;margin:28px 0 16px;padding:18px 10px;border-top:1px solid ${c};border-bottom:1px solid ${c}"><strong style="color:${c};letter-spacing:3px">感谢阅读</strong><div style="color:#667774;font-size:14px;margin-top:6px">欢迎关注，下一篇见。</div></section>`
  ];
  insertMarkup(cards[Number(i)]+'<p><br></p>');$('#samples').hidden=true
 },
 richCopy:async id=>{
  if(richBusy)return toast('请等待图片处理完成');
  let data;
  if(id)data={id};else{pullDoc();data={doc:draft.doc,theme:draft.theme}}
  const result=await call('richCopy',data,'正在生成含图片的公众号排版');
  toast('已复制排版正文'+(result.images?' · 含 '+result.images+' 张图片':'')+'，请在目标编辑器中核对')
 },
 copyImage:async key=>{await call('copyImage',{key});toast('已复制图片，可直接粘贴')},
 readArticle:id=>readArticle(id?works[id]:draft,!id)
});
