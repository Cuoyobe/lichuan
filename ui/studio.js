'use strict';
const Studio=(()=>{
 const types={video:['视频','film'],audio:['音频','audio-lines'],image:['图片','image']};
 const targets={video:['mp4','mov','mkv','webm'],audio:['wav','mp3','m4a','flac','aac'],image:['png','jpg','webp']};
 const qualities=[['auto','智能保真'],['best','极高画质'],['high','高画质'],['medium','均衡'],['small','体积优先']];
 const lossless=f=>['wav','flac'].includes(f);
 const commonRates=['32000','44100','48000'];
 const ratesFor=f=>f==='webm'?['48000']:f==='mp3'?commonRates:[...commonRates,'88200','96000',...(lossless(f)?['176400','192000']:[])];
 const codecLabel=c=>({h264:'H.264',hevc:'H.265',libx264:'H.264',libx265:'H.265','libvpx-vp9':'VP9'}[c]||c?.toUpperCase()||'');
 const sizes=[['native','原始分辨率'],['4k','4K · 3840 × 2160'],['2k','2K · 2560 × 1440'],['1080','1080p · 1920 × 1080'],['720','720p · 1280 × 720'],['480','480p · 854 × 480'],['custom','自定义宽高']];
 const fmtName=f=>({m4a:'M4A · AAC',webm:'WebM',webp:'WebP'}[f]||f.toUpperCase());
 const defaults=k=>({fmt:targets[k][0],quality:'auto',size:'native',width:'1920',height:'1080',codec:'auto',preset:'fast',fps:'',crf:'',vb:'',sound:'auto',rate:'',ab:'',depth:'',channels:'',imageQ:''});
 const base=()=>({video:defaults('video'),audio:defaults('audio'),image:defaults('image')});
 const store={rows:[],folder:null,options:base(),category:'video',details:false,running:false,stopping:false,job:'',engine:true,summary:'',left:0,right:0};
 let current='',dragCount=0;
 const q=store;
 const buckets=()=>Object.keys(types).filter(k=>q.rows.some(r=>r.kind===k));

 const single=()=>q.rows.length===1;
 const kindLabel=k=>types[k][0];
 const mButton=(a,i,t,cls='',v='',disable=false)=>B(a,i,t,cls,v,'',disable?'disabled':'');
 const sizeText=r=>r.kind==='audio'?(r.sampleRate?Number(r.sampleRate)/1000+' kHz':''):(r.width+' × '+r.height);
 function duration(n){
    if(!n)return '';
    let sec=Math.max(1,Math.round(n)),m=Math.floor(sec/60),h=Math.floor(m/60);
    return (h?h+':':'')+(m%60).toString().padStart(2,'0')+':'+(sec%60).toString().padStart(2,'0')
 }

 function mount(k,area){
    current=k;area.className=k;
    if(k==='cover'){Cover.mount(area);return}
    area.innerHTML=`<div id="transBody"><section class="transMain"><div class="row transHead"><h1>格式转换</h1>
       <div class="line tight">${db?.config?mButton('studioLibrary','layers','从库中选','','convert',q.running):''}${mButton('transAdd','plus','添加文件','primary large','',q.running)}</div></div>
       <div id="transList"></div></section><section id="transPanel"></section></div>`;
    render();
    if($('.transRows'))$('.transRows').scrollTop=q.left;
    $('.transSettings').scrollTop=q.right
 }
 function unmount(){
    if(current==='cover')Cover.unmount();
    if(current==='convert'){
       q.left=$('.transRows')?.scrollTop||0;q.right=$('.transSettings')?.scrollTop||0
    }
    current='';dragCount=0
 }
 function resultLine(r){
   const state={new:'等待转换',queued:'排队中',running:'转换中',done:'已完成',error:'未完成',cancelled:'已取消'}[r.status]||'等待转换';
   const o=q.options[r.kind],target=fmtName(o.fmt)+(r.kind==='video'&&targets.video.includes(o.fmt)&&o.codec!=='auto'&&o.quality!=='copy'?' · '+codecLabel(o.codec):'');
   return `<div class="transResult ${r.status}"><span class="resultTag">${r.status==='done'?I('circle-check'):r.status==='error'?I('circle-x'):''}${state}${r.status==='running'?' '+Math.round(100*r.ratio)+'%':''}</span>
      <small title="${esc(r.output?.path||r.note||target)}" class="transStatus">${esc(r.note||'→ '+target)}</small>${r.output?`<small class="ellipsis outName" title="${esc(r.output.path)}">${esc(r.output.name)} · ${bytes(r.output.size)}</small>`:''}
      ${r.status==='running'?`<progress value="${r.ratio}" max="1"></progress>`:''}</div>`
 }
 function fileRow(r){
    let meta=[r.extension.toUpperCase(),sizeText(r),r.kind==='video'?codecLabel(r.codec):r.kind==='audio'&&r.bitrate?r.bitrate+' kbps':'',r.duration?duration(r.duration):'',bytes(r.size)].filter(Boolean);
    let thumb=r.kind==='image'?`<img src="${esc(r.src)}" alt="" loading="lazy">`:I(types[r.kind][1]);
    return `<div class="transItem" data-key="${r.id}"><div class="transIcon ${r.kind}">${thumb}</div><div class="transAbout"><b class="ellipsis" title="${esc(r.folder+'\\'+r.name)}">${esc(r.name)}</b><small>${esc(meta.join(' · '))}</small></div>${resultLine(r)}
    <div class="line tiny transActs">${r.output?ico('transLocate','folder-open','定位转换结果',r.output.result):''}${r.output&&r.kind==='image'?ico('transToCover','layers','用于制作封面',r.output.result):''}${!q.running?ico('transRemove','x','从列表移除',r.id):''}</div></div>`
 }
 const storable=()=>q.rows.filter(r=>r.output&&['video','image'].some(k=>targets[k].includes(q.options[r.kind].fmt))).map(r=>r.output.result);
 async function takeResults(){
    if(!db?.config||q.running)return;
    const picked=await call('toolTake',{results:storable()},'正在检查转换结果');
    await A.batch(null,null,null,picked)
 }
 function list(){
   const el=$('#transList');if(!el)return;
   const scroll=$('.transRows',el)?.scrollTop||0;
   if(!q.rows.length){
     el.innerHTML=`<button class="dropBox" data-a="transAdd">
        <span class="typeCards"><i>${I('image')}</i><i>${I('film')}</i><i>${I('audio-lines')}</i></span>
        <b>拖入视频、音频或图片</b><small>可多选，也可点击此处添加</small>
        <span class="extRow">${['MP4','MOV','MP3','WAV','JPG','PNG'].map(t=>'<span>'+t+'</span>').join('')}</span></button>
        <div class="introFeature">${I('shield-check')}优先保留原画质</div>`;
     return
   }
   el.innerHTML=`<div class="queueMeta row"><div class="line"><b>文件列表</b>${pill(q.rows.length+' 个','green')}<small>${bytes(q.rows.reduce((s,r)=>s+r.size,0))}</small></div>
   <div class="line tight queueActions">${db?.config&&storable().length&&!q.running?B('transTake','folder-input','结果入库','link sm'):''}${q.rows.some(r=>r.output)&&!q.running?B('transClean','list-checks','移除已完成','link sm'):''}${!q.running?B('transClear','trash-2','清空列表','basic sm'):''}</div></div>
   <div class="transRows">${q.rows.map(fileRow).join('')}</div>
   ${!q.running?B('transAdd','plus','继续添加文件','moreDrop'):''}`;
   $('.transRows',el).scrollTop=scroll
 }
 function optionsFor(k){
   const o=q.options[k],audio=targets.audio.includes(o.fmt),video=targets.video.includes(o.fmt);
   const copy=o.quality==='copy';
   const r={fmt:o.fmt,quality:o.quality,size:copy||audio?'native':o.size};
   if(copy)return r;
   if(r.size==='custom')Object.assign(r,{width:o.width,height:o.height});
   if(video){
      Object.assign(r,{codec:o.codec,sound:o.sound});
      if(single())Object.assign(r,{preset:o.preset,crf:o.crf,vb:o.vb,fps:o.fps})
   }
   if(audio||(video&&o.sound!=='mute')){
      Object.assign(r,{rate:o.rate,channels:o.channels});
      if(lossless(o.fmt))r.depth=o.depth;
      else r.ab=o.ab
   }
   if(single()&&k==='image'&&['webp','jpg'].includes(o.fmt))r.imageQ=o.imageQ;
   return r
 }
 const advancedFields=['preset','fps','crf','vb','imageQ'];
 function customized(k){
   let o=optionsFor(k),base=defaults(k);
   return [...advancedFields,...(k==='video'?['sound','ab','channels','rate']:[])].some(p=>p in o&&o[p]!==base[p])
 }
 function resetCustom(k,batch=false){
   const o=q.options[k],std=defaults(k);
   const props=advancedFields.concat(k==='video'&&!batch?['sound','ab','channels','rate']:[]);
   for(const prop of props)o[prop]=std[prop]
 }
 function hint(k){
   const o=optionsFor(k);
   if(o.quality==='copy')return '编码不兼容时跳过该文件。';
   if(targets.audio.includes(o.fmt)){
      if(k==='video')return '提取第一条音轨。';
      if(lossless(o.fmt))return o.rate||o.channels||o.depth?'修改参数会改变音频采样。':'无损格式，码率由音频参数决定。';
      return o.ab||o.rate||o.channels?'':'编码兼容时保留原音轨。'
   }
   if(k==='image'){
      if(o.fmt==='jpg'&&q.rows.some(r=>r.kind==='image'&&r.alpha))return 'JPG 会将透明区域填为白色。';
      if(o.fmt==='webp'&&o.imageQ)return '指定压缩质量后将使用有损 WebP。';
      return ''
   }
   if(o.sound==='mute')return '移除所有音轨。';
   if(o.quality!=='auto'||o.size!=='native'||o.fps||o.vb||o.crf||(o.preset&&o.preset!=='fast'))return '将按所选参数重新编码视频。';
   if(o.codec!=='auto')return '编码不同时会重新编码。';
   if(o.sound==='encode'||o.rate||o.ab||o.channels)return '只调整音频时，视频优先直拷。';
   return ''
 }
 function settings(){
   const tab=q.category,o=q.options[tab],groups=buckets(),audio=targets.audio.includes(o.fmt),video=targets.video.includes(o.fmt),isImage=tab==='image',copy=o.quality==='copy';
   const sel=(key,t,pairs,extra='')=>`<label>${t}<select data-topt="${key}" ${extra}>${options(pairs,o[key])}</select></label>`;
   const num=(key,t,min,max,ph='自动',step=1)=>`<label>${t}<input type="number" min="${min}" max="${max}" step="${step}" value="${esc(o[key])}" placeholder="${ph}" data-topt="${key}"></label>`;
   const choices=(arr,format,automatic='自动')=>[['',automatic],...arr.map(k=>[String(k),format(k)])];
   const pair=(a,b)=>`<div class="transPair">${a}${b}</div>`;
   const quality=video?[...qualities,['copy','仅换封装 · 不转码']]:[['auto',o.fmt==='webp'?'无损':'自动'],['best','极高'],['high','高'],['medium','均衡'],['small','体积优先']];
   const codecs=[['auto','自动 · 优先保留'],...(o.fmt==='webm'?[['libvpx-vp9','VP9']]:[['libx264','H.264 / AVC'],['libx265','H.265 / HEVC']])];
   const audioParams=()=>{
     let bit=lossless(o.fmt)?sel('depth','位深',choices(['16','24',...(o.fmt==='wav'?['f32']:[])],v=>v==='f32'?'32 bit 浮点':v+' bit')):
       sel('ab',video?'音频目标码率':'目标码率',choices([64,96,128,160,192,224,256,320],v=>v+' kbps'));
     let rate=sel('rate','采样率',choices(ratesFor(o.fmt),v=>(+v/1000)+' kHz'));
     let channels=sel('channels','声道',[['','自动'],['1','单声道'],['2','立体声']]);
     return bit+pair(rate,channels)
   };
   const selectedFormats=audio?targets.audio:targets[tab];
   const format=`<div class="transFmtField"><label for="transFmt">目标格式</label>${tab==='video'?B('transMode',audio?'video':'audio-lines',audio?'转换视频':'提取音频','link sm',audio?'video':'audio'):''}
      <select id="transFmt" data-topt="fmt">${options(selectedFormats.map(k=>[k,fmtName(k)+(lossless(k)?' · 无损':'')]),o.fmt)}</select></div>`;
   const sizeUI=sel('size','分辨率',sizes)+(o.size==='custom'?pair(num('width','宽度 px',16,8192,'',video?2:1),num('height','高度 px',16,8192,'',video?2:1))+'<small>等比缩放并补边'+(video?'，宽高需为偶数。':'。')+'</small>':o.size!=='native'?'<small>按比例适配，竖屏自动调换宽高。</small>':'');
   let fields='',advanced='';
   if(audio){
      if(!copy)fields=audioParams();
      fields+=`<label class="copyAudio"><input type="checkbox" data-topt="direct" ${copy?'checked':''}>仅复制原音轨，不转码</label>`
   }else if(video){
      fields=(copy?'':sel('codec','视频编码',codecs))+sel('quality','画质',quality)+(copy?'':sizeUI);
      if(!copy){
        if(single()){
          advanced=pair(sel('preset','编码速度',[['ultrafast','极速'],['veryfast','很快'],['fast','较快'],['medium','标准'],['slow','较慢'],['slower','精细']]),num('fps','帧率 fps',1,240,'原帧率','.001'))+
            pair(num('crf','质量 CRF',0,51,'跟随预设'),num('vb','视频码率 kbps',100,500000,'自动'))+'<small>填写码率后优先按码率编码。</small>'
        }
        advanced+=sel('sound','音轨',[['auto','自动 · 优先保留'],['encode',o.fmt==='webm'?'重编码为 Opus':'重编码为 AAC'],['mute','移除全部音轨']]);
        if(o.sound!=='mute')advanced+=audioParams()
      }
   }else if(isImage){
      fields=(o.fmt==='png'?'':sel('quality','图片质量',quality))+sizeUI;
      if(single()&&['webp','jpg'].includes(o.fmt))advanced=num('imageQ','压缩质量（1 至 100）',1,100,'跟随预设')
   }
   const note=hint(tab);
   return `<div class="row"><h2>输出设置</h2>${q.rows.length>1?pill('批量','green'):''}</div>
    ${groups.length===1?'':`<div class="convKinds">${(groups.length?groups:Object.keys(types)).map(k=>mButton('transType',types[k][1],kindLabel(k)+(groups.length?' '+q.rows.filter(x=>x.kind===k).length:''),tab===k?'on':'',k)).join('')}</div>`}
    <fieldset class="transOptions" ${q.running?'disabled':''}>${format}${fields}
      <div id="transHint" class="transNote" ${note?'':'hidden'}>${I('info')}<span>${esc(note)}</span></div>
      ${advanced?`<button class="transAdvanced" type="button" data-a="transAdv" aria-expanded="${q.details}">${I('sliders-horizontal')}${single()?'高级参数':'音轨设置'}<span id="advState">${customized(tab)?'已自定义':''}</span><span class="gap"></span>${I(q.details?'chevron-up':'chevron-down')}</button>`:''}
      ${advanced&&q.details?`<div class="advBody">${advanced}${B('transReset','rotate-ccw','重置参数','link sm')}</div>`:''}
    </fieldset>`
 }
 function updateHint(){
    const el=$('#transHint');if(!el)return;
    const t=hint(q.category);el.hidden=!t;$('span',el).textContent=t;
    if($('#advState'))$('#advState').textContent=customized(q.category)?'已自定义':''
 }
 function folderName(path){
   const parts=path.split(/[\\/]/);
   return path.length>27&&parts.length>2?parts[0]+'\\…\\'+parts.slice(-2).join('\\'):path
 }
 function panel(restoreScroll=false){
   const el=$('#transPanel');if(!el)return;
   const scroll=restoreScroll?$('.transSettings',el)?.scrollTop||0:0;
   el.innerHTML=`<div class="transSettings">${settings()}</div><div class="transOutput">
     <div class="row"><b>保存到</b>${q.folder?B('transOpenFolder','folder-open','打开目录','link sm'):''}</div>
     <button class="transPath" data-a="transFolder" title="${esc(q.folder?.path||'选择输出目录')}" ${q.running?'disabled':''}>${I('folder')}<span>${esc(q.folder?folderName(q.folder.path):'选择输出目录')}</span>${I('chevron-right')}</button>
     <div id="transSummary"></div>
     ${q.running?mButton('transStop','circle-stop',q.stopping?'正在停止…':'停止转换','stopAction','',q.stopping):mButton('transRun','play',actionTitle(),'primary large','',!q.rows.length||!q.engine)}
     ${q.engine?'':'<small class="danger">找不到转换引擎，请完整解压程序。</small>'}</div>`;
   $('.transSettings',el).scrollTop=scroll;
   const tip=$('.introFeature');
   if(tip)tip.innerHTML=I('shield-check')+(targets.audio.includes(q.options[q.category].fmt)?'保留原文件':'优先保留原画质');
   summary()
 }
 function actionTitle(){
    const n=q.rows.filter(r=>r.status!=='done').length;
    return !q.rows.length?'开始转换':n===0?'再次转换 · '+q.rows.length+' 个':(q.rows.some(r=>r.status==='error'||r.status==='cancelled')?'转换未完成的文件':'开始转换')+' · '+n+' 个'
 }
 function summary(){
    let box=$('#transSummary');if(!box)return;
    if(!q.running){box.innerHTML=q.summary?`<div class="summaryText">${esc(q.summary)}</div>`:'';return}
    let sum=q.rows.reduce((n,r)=>n+(['done','error'].includes(r.status)?1:r.ratio||0),0),t=Math.round(sum/q.rows.length*100);
    box.innerHTML=`<div class="row sub"><span>当前进度</span><b>${t}%</b></div><progress value="${sum}" max="${q.rows.length}"></progress>`
 }
 function render(){if(current!=='convert')return;
    let groups=buckets();if(groups.length&&!groups.includes(q.category))q.category=groups[0];

    for(let b of $$('#transBody>.transMain>.row button'))b.disabled=q.running;
    list();panel()
 }
 function onMessage(m){
   if(m.studio==='engine'){q.engine=m.engine;if(current==='convert')panel(true);return}
   if(m.studio==='scan'){
      if(wait.open){$('#caption').textContent='读取文件信息';$('#percent').textContent=m.count+' / '+m.total;$('#progress').value=m.count/m.total}return
   }
   if(m.job!==q.job)return;
   if(m.status==='end'){
      q.running=false;q.stopping=false;
      for(let r of q.rows)if(['queued','running'].includes(r.status)){r.status='cancelled';r.note='未生成结果';r.ratio=0}
      q.summary=`本次完成 ${m.ok} 个${m.failed?' · 失败 '+m.failed+' 个':''}${m.canceled?' · 取消 '+m.canceled+' 个':''}`;
      render();if(current!=='convert')toast('格式转换 · '+q.summary);return
   }
   const r=q.rows.find(x=>x.id===m.key);if(!r)return;
   r.status=m.status;r.note=m.note;r.ratio=m.ratio;
   if(m.status==='done')r.output=m;
   const el=$('.transItem[data-key="'+r.id+'"]');if(!el)return;
   if(m.status==='running')$('.transResult',el).outerHTML=resultLine(r);
   else el.outerHTML=fileRow(r);
   summary()
 }
 async function add(d={},drop=null){
    if(q.running)return toast('等待当前批次完成后再添加');
    const files=await call('toolAdd',d,'正在读取本地文件',drop);if(!files)return;
    const count=q.rows.length;
    const seen=new Set(q.rows.map(x=>x.id));
    for(let r of files.good)if(!seen.has(r.id)){seen.add(r.id);q.rows.push({...r,status:'new',ratio:0,note:''})}
    if(!count&&q.rows.length)q.category=q.rows[0].kind;
    if(q.rows.length>1&&count<2){
       const extra=Object.keys(types).some(k=>advancedFields.some(p=>q.options[k][p]!==defaults(k)[p]));
       Object.keys(types).forEach(k=>resetCustom(k,true));q.details=false;
       if(extra)toast('批量转换已保留通用设置，单文件参数已重置')
    }
    q.summary='';render();
    if(files.bad.length)showBad(files.bad);
    else if(count===q.rows.length)toast('文件已在列表中')
 }
 function showBad(bad){message('有 '+bad.length+' 个文件无法添加',bad.slice(0,12).map(b=>b.name+'　'+b.error).join('\n'))}
 function removeRows(filter,clear=false){
    if(q.running)return;
    const gone=q.rows.filter(filter);
    if(gone.length)bridge.postMessage({op:'toolForget',n:0,data:{keys:gone.map(x=>x.id),results:gone.map(x=>x.output?.result).filter(Boolean)}});
    q.rows=q.rows.filter(r=>!filter(r));
    if(clear){q.options=base();q.details=false}
    if(!q.rows.length)q.details=false;
    q.summary='';render()
 }
 function invalidate(kind){
    q.summary='';
    for(let r of q.rows)if(!kind||r.kind===kind){r.status='new';r.output=null;r.ratio=0;r.note=''}
 }
 async function folder(){const chosen=await call('toolFolder');if(chosen){const changed=chosen.path!==q.folder?.path;q.folder=chosen;if(changed)invalidate();list();panel(true)}return chosen}
 async function start(){
    if(!q.rows.length||q.running)return;
    if(!q.folder&&!(await folder()))return;
    if(single()&&customized(q.category)&&!q.details){
       q.details=true;panel(true);
       if(!$$('.transOptions input').every(el=>el.reportValidity()))return;
       q.details=false;panel(true)
    }
    if(!$$('.transOptions input').every(el=>el.reportValidity()))return;
    let active=q.rows.filter(r=>r.status!=='done');
    if(!active.length)active=q.rows;
    let items=active.map(r=>({key:r.id,options:optionsFor(r.kind)}));
    for(let x of items){
       const o=x.options;
       if(o.size==='custom'&&(!o.width||!o.height||+o.width<16||+o.height<16||+o.width>8192||+o.height>8192||+o.width*+o.height>34000000))return toast('请检查自定义分辨率，最大 3400 万像素');
       if(o.size==='custom'&&targets.video.includes(o.fmt)&&(+o.width%2||+o.height%2))return toast('视频宽高请使用偶数')
    }
    q.job=newId();q.running=true;q.stopping=false;q.summary='';
    for(let r of active)Object.assign(r,{status:'queued',note:'',ratio:0,output:null});
    render();
    try{await call('toolStart',{job:q.job,items,folder:q.folder.id})}
    catch(e){q.running=false;invalidate();render();throw e}
 }
 function library(kind){
   if(!db?.config)return toast('请先打开素材库');
   let selected=new Set();
   const d=modal('从素材库选择',`<div class="row wrap mb"><label class="search">${I('search')}<input type="search" id="studio-search" placeholder="搜索文件名或编号"></label><span class="gap"></span>${MediaGroups.pickerSelect("studio-group")}<select id="studio-filter">${options([['','全部用途'],['planned','待发布'],['unused','未使用'],['used','已使用']],'')}</select></div><div id="studio-choices"></div>`,`<span class="sub gap" id="studio-count">已选 0 份</span>${B('close','','取消')}<button id="studio-apply" class="primary">添加选中素材</button>`,885,'','studio-library');
   function refresh(){
     const scope=$('#studio-group')?.value||'',bucket=$('#studio-filter').value,val=$('#studio-search').value;
     const rows=db.assets.filter(a=>!a.trashedAt&&!a.missing&&(kind==='convert'||!isVid(a))&&(!bucket||a.bucket===bucket)&&MediaGroups.matches(a,scope)&&match(val,a.name,a.rel)).reverse();
     const box=$('#studio-choices');releaseVideos(box);
     box.innerHTML=rows.length?`<div class="mediaGrid">${rows.slice(0,120).map(a=>`<button type="button" data-art-pick="${a.sha}" class="card ${selected.has(a.sha)?'on':''}">${photo(a,false,`<span class="type">${esc(a.role)}</span>`)}<div class="cardinfo"><h3 class="ellipsis">${esc(a.name)}</h3><small>${bytes(a.size)}</small></div></button>`).join('')}</div>${rows.length>120?'<p class="sub mt8">已显示最近 120 份，请搜索查看更多。</p>':''}`:empty('images','没有符合条件的素材','可直接从电脑添加。');
     observe()
   }
   $('#studio-choices').onclick=e=>{
     const b=e.target.closest('[data-art-pick]');if(!b)return;
     const k=b.dataset.artPick;
     if(selected.has(k))selected.delete(k);
     else{if(kind==='cover'&&selected.size>=Cover.available())return toast('最多使用 10 个图层');selected.add(k)}
     b.classList.toggle('on',selected.has(k));$('#studio-count').textContent='已选 '+selected.size+' 份'
   };
   if($('#studio-group'))$('#studio-group').onchange=refresh;
   $('#studio-filter').onchange=refresh;$('#studio-search').oninput=refresh;
   $('#studio-apply').onclick=()=>{
     if(!selected.size)return toast('请先选择素材');
     close(d);(kind==='convert'?add:Cover.add)({assets:[...selected]}).catch(err)
   };
   refresh()
 }
 Object.assign(A,{
    studioLibrary:library,
    transMode:k=>{if(q.running)return;q.options.video={...defaults('video'),fmt:targets[k][0]};q.details=false;invalidate('video');list();panel()},
    transAdd:()=>add(),transType:k=>{q.category=k;q.details=false;panel()},
    transRemove:k=>removeRows(r=>r.id===k),
    transClean:()=>removeRows(r=>!!r.output),
    transClear:()=>removeRows(()=>true,true),
    transAdv:()=>{q.details=!q.details;panel(true);if(q.details)$('.transAdvanced')?.scrollIntoView({block:'start'})},
    transReset:()=>{resetCustom(q.category);invalidate(q.category);list();panel(true)},
    transFolder:folder,transRun:start,transTake:takeResults,
    transStop:async()=>{q.stopping=true;panel(true);await call('toolStop')},
    transLocate:result=>call('toolShow',{result}),transOpenFolder:()=>call('toolShow',{folder:q.folder?.id}),
    transToCover:async result=>{nav('cover');await Cover.add({result})}
 });
 document.addEventListener('change',e=>{
    const opt=e.target.dataset.topt;
    if(!opt||q.running||current!=='convert')return;
    let obj=q.options[q.category];
    if(opt==='fmt'){
       const fmt=e.target.value,next={...defaults(q.category),fmt};
       if(targets.audio.includes(fmt)&&targets.audio.includes(obj.fmt)){
          next.channels=obj.channels;
          if(ratesFor(fmt).includes(obj.rate))next.rate=obj.rate;
          if(!lossless(fmt)&&!lossless(obj.fmt))next.ab=obj.ab;
          if(lossless(fmt)&&lossless(obj.fmt)&&obj.depth!=='f32')next.depth=obj.depth
       }
       if(targets.video.includes(fmt)&&targets.video.includes(obj.fmt)){
          for(const v of ['size','width','height','quality','fps','vb','crf','preset','sound','ab','channels'])next[v]=obj[v];
          if(![obj.fmt,fmt].includes('webm'))next.codec=obj.codec;
          if(ratesFor(fmt).includes(obj.rate))next.rate=obj.rate
       }
       if(q.category==='image')for(const v of ['size','width','height'])next[v]=obj[v];
       q.options[q.category]=next;q.details=false
    }else if(opt==='direct')obj.quality=e.target.checked?'copy':'auto';
    else obj[opt]=e.target.value;
    if(opt==='quality'){
       if(obj.quality==='copy'){obj.size='native';q.details=false;resetCustom(q.category)}
       obj.crf='';obj.vb='';obj.imageQ=''
    }
    invalidate(q.category);list();
    if(e.target.tagName==='SELECT'||opt==='direct')panel(true);
    else {updateHint();summary()}
 });
 document.addEventListener('input',e=>{
    if(e.target.type==='number'&&e.target.dataset.topt&&!q.running){
       q.options[q.category][e.target.dataset.topt]=e.target.value;
       updateHint()
    }
 });
 function canDrop(e){
    return current&&!$('dialog[open]')&&Array.from(e.dataTransfer?.types||[]).includes('Files')
 }
 const clearDrop=()=>{dragCount=0;$('#studioArea')?.classList.remove('onDrop')};
 document.addEventListener('dragenter',e=>{if(canDrop(e)){dragCount++;$('#studioArea').classList.add('onDrop')}});
 document.addEventListener('dragleave',e=>{if(dragCount&&--dragCount<=0)clearDrop()});
 document.addEventListener('dragover',e=>{
   if(e.defaultPrevented||!Array.from(e.dataTransfer?.types||[]).includes('Files'))return;
   e.preventDefault();e.dataTransfer.dropEffect=canDrop(e)?'copy':'none'
 });
 document.addEventListener('drop',e=>{
    if(e.defaultPrevented||!Array.from(e.dataTransfer?.types||[]).includes('Files'))return;
    e.preventDefault();clearDrop();if(!canDrop(e)||pending.size)return;
    const files=Array.from(e.dataTransfer.files||[]);
    if(!files.length)return toast('请拖入本机文件，或使用添加按钮');
    (current==='cover'?Cover.add:add)({},files).catch(err)
 });
 return {mount,unmount,message:onMessage,showBad,get current(){return current},get running(){return q.running},get queue(){return q}}
})();
