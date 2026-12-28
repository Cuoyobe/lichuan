'use strict';
document.addEventListener('click',async e=>{
 let b=e.target.closest('[data-a]');if(!b||b.disabled||pending.size||mediaBusy)return;
 let fn=A[b.dataset.a];if(!fn)return;
 try{await fn(b.dataset.v||'',b,b.closest('dialog'))}catch(error){err(error)}
});
document.addEventListener('change',e=>{
 let k=e.target.dataset.filter;
 if(k){filters[k]=e.target.value;curpage=1;list()}
});
document.addEventListener('input',e=>{
 if(e.target.id==='query'){filters.q=e.target.value;curpage=1;list()}
});
document.addEventListener('keydown',e=>{
 if(e.target.matches('[role=button]')&&(e.key==='Enter'||e.key===' ')){e.preventDefault();e.target.click()}
 if(!db?.config||pending.size||$('#index-setup'))return;
 if(e.ctrlKey&&e.key.toLowerCase()==='s'&&$$('dialog[open]').at(-1)?.id==='editor'){e.preventDefault();A.save().catch(err)}
 if($('dialog[open]')||isTool(page))return;
 if(e.ctrlKey&&e.key.toLowerCase()==='n'){e.preventDefault();A.new()}
 if(e.ctrlKey&&e.key.toLowerCase()==='f'){e.preventDefault();$('#query')?.focus()}
});
wait.oncancel=e=>e.preventDefault();
(async()=>{
 try{let data=await call('init',{},'正在打开素材库');if(data){setDb(data);nav()}else welcome()}
 catch(e){welcome();message('未能打开上次使用的素材库',e.message+'\n\n若已更换硬盘或移动目录，请重新选择库文件夹。')}
})();
