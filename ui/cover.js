'use strict';
/* Cover documents hold logical pixels. The tools and selection live outside the artwork. */
const Cover=(()=>{
 const blank=()=>({width:1920,height:1080,bg:'#ffffff',transparent:false,items:[]});
 const sizes=[['1920x1080','16:9 · 横屏 1920 × 1080'],['3840x2160','16:9 · 4K 3840 × 2160'],['1280x720','16:9 · 横屏 1280 × 720'],['1080x1920','9:16 · 竖屏 1080 × 1920'],['1080x1440','3:4 · 竖图 1080 × 1440'],['1200x900','4:3 · 横图 1200 × 900'],['1080x1080','1:1 · 方图 1080 × 1080'],['900x383','公众号首图 900 × 383'],['custom','自定义尺寸…']];
 const fonts=[['Microsoft YaHei','微软雅黑'],['SimHei','黑体'],['SimSun','宋体'],['KaiTi','楷体'],['FangSong','仿宋'],['Arial','Arial'],['Georgia','Georgia'],['Impact','Impact']];
 const names={image:'图片',text:'文字',rect:'色块'};
 const pics=new Map(),nodes=new Map();
 let doc=blank(),sel='',saved=JSON.stringify(doc),title='未命名封面';
 let history=[],again=[],lastField=null,dragId='',loading=false,changed=false;
 let stage,observer,art,handles,frame,scale=1,trans;
 const chosen=()=>doc.items.find(x=>x.id===sel);
 const clamp=(n,min,max)=>Math.min(max,Math.max(min,n));
 const available=()=>10-doc.items.length;
 const measure=(w,h)=>w+' × '+h;
 const angle=a=>(a%360+540)%360-180;
 const editing=()=>!!stage&&Studio.current==='cover';
 const state=()=>({data:JSON.stringify(doc),sel});
 const topmost=()=>!$('dialog[open]');
 const checkRoom=()=>{if(available())return true;toast('最多支持 10 个图层，请先删除不需要的图层');return false};
 const button=(a,i,t,v='',cls='',dis=false)=>B(a,i,t,cls,v,t,dis?'disabled':'');
 const icon=(a,i,t,v='',dis=false)=>ico(a,i,t,v,dis?'disabled':'');
 function checkpoint(field=null){
    if(!field||lastField!==field){
       history.push(state());if(history.length>40)history.shift();
       again=[];
    }
    lastField=field
 }
 function buttons(){
    const dirtyNow=saved!==JSON.stringify(doc);
    if(dirtyNow!==changed){changed=dirtyNow;bridge.postMessage({op:'coverDirty',data:changed})}
    if(!editing())return;
    $('[data-a=cvUndo]').disabled=!history.length;
    $('[data-a=cvRedo]').disabled=!again.length;
    $('#cvCount').textContent=doc.items.length+' / 10';
    $('#cvTitle').textContent=title+(changed?' · 未保存':'');
    $('#cvTitle').title=$('#cvTitle').textContent;
    for(let b of $$('.cvTools [data-a=cvImage],.cvTools [data-a=cvText],.cvTools [data-a=cvRect],.cvTools [data-a=studioLibrary]'))b.disabled=!available();
    $('#cvEmpty').hidden=doc.items.length>0||doc.width/doc.height<.35||doc.width/doc.height>3.8;
    $('#cvEmpty').classList.toggle('narrow',doc.width*scale<300);
 }
 function collect(){
    const keep=new Set();
    function include(model){for(let item of model.items)if(item.kind==='image')keep.add(item.asset)}
    include(doc);
    // Limit the decoded images retained only by Undo. Always keep the current artwork.
    let extra=0;
    for(let i=history.length-1;i>=0;i--){
      const old=JSON.parse(history[i].data);
      const added=new Set(old.items.filter(x=>x.kind==='image'&&!keep.has(x.asset)).map(x=>x.asset));
      for(const key of added){const im=pics.get(key);if(im)extra+=im.naturalWidth*im.naturalHeight*4}
      if(extra>96*1024*1024){history.splice(0,i+1);buttons();break}
      include(old)
    }
    for(let s of again)include(JSON.parse(s.data));
    for(let key of pics.keys())if(!keep.has(key))pics.delete(key);
    return call('toolFree',{refs:[...keep]})
 }
 function undo(back){
    let from=back?history:again;if(!from.length)return;
    let next=from.pop();(back?again:history).push(state());
    doc=JSON.parse(next.data);sel=next.sel;lastField=null;refresh(true)
 }
 function adopt(model,caption){
    doc=model;title=caption;history=[];again=[];lastField=null;
    sel=doc.items.at(-1)?.id||'';saved=JSON.stringify(doc);
    refresh(true);saved=JSON.stringify(doc);buttons();collect().catch(err)
 }
 function permit(prompt,fn){
    if(changed)return confirmBox(prompt,'当前工程有未保存的修改。继续会丢失这些修改，可以先取消并保存工程。','继续',fn);
    return fn()
 }
 async function decode(pictures){
    let ready=[];
    for(let p of pictures){
       let im=new Image();im.src=p.src;
       try{await im.decode()}catch(e){await collect();throw Error('无法解码该图层图片，请先将它转换为 PNG 或 JPG。')}
       ready.push([p.id,im]);
    }
    for(let [id,im] of ready)pics.set(id,im)
 }
 async function open(){
    if(loading)return;loading=true;
    try{
      const data=await call('toolOpen',{},'正在读取工程');if(!data)return;
      await decode(data.pictures);adopt(data.layout,data.name);toast('已打开工程，包含 '+doc.items.length+' 个图层')
    }finally{loading=false}
 }
 async function save(){
    if(loading)return;
    const snapshot=JSON.stringify(doc);
    const path=await call('toolProject',{layout:doc},'正在保存封面工程');if(!path)return;
    title=path.split(/[\\/]/).pop().replace(/\.lccover$/i,'');saved=snapshot;lastField=null;buttons();toast('已保存工程，图层图片已一并打包')
 }
 function shape(q,interactive){
    const base={id:q.id,x:q.x,y:q.y,opacity:q.opacity,rotation:q.rot,draggable:!!interactive&&!q.locked,listening:!!interactive&&!q.locked};
    let node;
    if(q.kind==='text'){
       node=new Konva.Text({...base,text:q.text,fontSize:q.size,fontFamily:q.font,fontStyle:q.bold?'bold':'normal',
         fill:q.color,wrap:'none',lineHeight:q.line,letterSpacing:q.spacing,align:q.align,stroke:q.outline,strokeWidth:q.stroke,
         lineJoin:'round',fillAfterStrokeEnabled:true,shadowEnabled:q.shadow,shadowColor:'#001312',shadowOpacity:.55,
         shadowBlur:q.size*.13,shadowOffset:{x:0,y:q.size*.04},perfectDrawEnabled:false});
       q.w=Math.max(.1,node.width());q.h=Math.max(.1,node.height())
    }else if(q.kind==='rect'){
       node=new Konva.Rect({...base,width:q.w,height:q.h,fill:q.color,cornerRadius:q.corner})
    }else{
       const img=pics.get(q.asset),filter=`brightness(${q.brightness}%) contrast(${q.contrast}%) saturate(${q.saturation}%)`;
       node=new Konva.Image({...base,width:q.w,height:q.h,image:img,scaleX:q.flip?-1:1,perfectDrawEnabled:false,
         sceneFunc(ctx,n){
           const c=ctx._context;c.save();c.imageSmoothingEnabled=true;c.imageSmoothingQuality='high';
           if(q.brightness!==100||q.contrast!==100||q.saturation!==100)c.filter=filter;
           c.drawImage(img,0,0,n.width(),n.height());c.restore()
         }})
    }
    node.offset({x:q.w/2,y:q.h/2});
    if(!interactive)return node;
    node.on('mousedown touchstart',()=>{if(sel!==q.id)selectLayer(q.id)});
    node.on('dblclick dbltap',()=>{if(q.kind==='text'&&!q.locked)focusText()});
    node.on('dragstart transformstart',()=>{checkpoint();$('#cvCanvas').style.cursor='grabbing'});
    node.on('dragend transformend',()=>{
       if(!editing())return;
       $('#cvCanvas').style.cursor='default';
       q.x=clamp(node.x(),-999999,999999);q.y=clamp(node.y(),-999999,999999);q.rot=angle(node.rotation());
       const sx=Math.abs(node.scaleX()),sy=Math.abs(node.scaleY());
       if(q.kind==='text'){
          q.size=clamp(q.size*sx,1,4000);q.stroke=clamp(q.stroke*sx,0,128);q.spacing=clamp(q.spacing*sx,-20,150);
       }else{
          q.w=clamp(q.w*sx,.1,999999);q.h=clamp(q.h*sy,.1,999999)
       }
       requestAnimationFrame(()=>{if(editing()){paint();properties(true);buttons()}})
    });
    node.on('mouseenter',()=>{$('#cvCanvas').style.cursor='move'});
    node.on('mouseleave',()=>{$('#cvCanvas').style.cursor='default'});
    return node
 }
 function scene(interactive,offsetX,offsetY,factor){
    const g=new Konva.Group({x:offsetX,y:offsetY,scaleX:factor,scaleY:factor,clipX:0,clipY:0,clipWidth:doc.width,clipHeight:doc.height});
    if(!doc.transparent)g.add(new Konva.Rect({x:0,y:0,width:doc.width,height:doc.height,fill:doc.bg,listening:false}));
    for(let item of doc.items){
       if(item.hidden)continue;
       const node=shape(item,interactive);g.add(node);if(interactive)nodes.set(item.id,node)
    }
    return g
 }
 function selection(){
    trans.nodes([]);
    let item=chosen(),node=nodes.get(sel);
    if(node&&item&&!item.hidden&&!item.locked){
       const rect=item.kind==='rect';
       trans.keepRatio(!rect);
       trans.enabledAnchors(rect?['top-left','top-center','top-right','middle-right','bottom-right','bottom-center','bottom-left','middle-left']:['top-left','top-right','bottom-left','bottom-right']);
       trans.nodes([node])
    }
    handles.batchDraw()
 }
 function paint(){
    if(!editing()||!frame)return;
    trans.nodes([]);nodes.clear();art.destroyChildren();
    art.add(scene(true,frame.x,frame.y,scale));
    art.batchDraw();selection()
 }
 function fit(){
    if(!editing())return;
    const view=$('#cvView'),w=view.clientWidth,h=view.clientHeight;
    if(!w||!h)return;
    stage.size({width:w,height:h});
    scale=Math.min(Math.max(1,w-72)/doc.width,Math.max(1,h-88)/doc.height);
    const width=doc.width*scale,height=doc.height*scale;
    frame={x:Math.round((w-width)/2),y:Math.round((h-height)/2)+7};
    Object.assign($('#cvPaper').style,{left:frame.x+'px',top:frame.y+'px',width:width+'px',height:height+'px'});
    $('#cvScale').textContent=measure(doc.width,doc.height)+' px   ·   '+Math.round(100*scale)+'%';
    paint();buttons()
 }
 function selectLayer(id){
    sel=id;lastField=null;selection();stack();properties();
    $('.cvLayer.active')?.scrollIntoView({block:'nearest'})
 }
 function refresh(fitAll=false){
    if(!editing()){buttons();return}
    if(fitAll){settings();fit()}else paint();
    stack();properties();buttons();
    $('.cvLayer.active')?.scrollIntoView({block:'nearest'})
 }
 function focusText(){let box=$('#cvCopy');if(box){box.focus();box.select()}}
 function layer(kind){
    return {kind,id:newId(),name:names[kind],x:doc.width/2,y:doc.height/2,w:doc.width*.66,h:doc.height*.23,rot:0,opacity:1,hidden:false,locked:false}
 }
 function place(q,mode){
    let img=pics.get(q.asset);let factor=(mode==='fill'?Math.max:Math.min)(doc.width/img.naturalWidth,doc.height/img.naturalHeight);
    if(mode==='element')factor*=.54;
    q.w=clamp(img.naturalWidth*factor,.1,999999);q.h=clamp(img.naturalHeight*factor,.1,999999);q.x=doc.width/2;q.y=doc.height/2;q.rot=0;
 }
 async function add(data={},drop=null){
    if(!checkRoom()||loading)return;
    if((drop?.length||data.assets?.length||1)>available())return toast('还可以添加 '+available()+' 个图层，请减少选择数量');
    loading=true;
    try{
      const dataIn=await call('toolImage',{...data,room:available()},'正在读取图层图片',drop);if(!dataIn)return;
      const incoming=dataIn.good;
      if(incoming.length>available()){await collect();return toast('还可以添加 '+available()+' 个图层，请减少选择数量')}
      if(incoming.length){
         await decode(incoming);
         if(!editing()||incoming.length>available()){await collect();return}
         checkpoint();
         for(let f of incoming){
            let q=Object.assign(layer('image'),{name:f.name,asset:f.id,brightness:100,contrast:100,saturation:100,flip:false});
            place(q,doc.items.length?'element':'fit');
            doc.items.push(q);sel=q.id
         }
         refresh();
         await collect();
         if(incoming.some(f=>f.reduced))toast('封面图层按最长边 4096 像素等比载入，原图未修改')
      }
      if(dataIn.bad.length)Studio.showBad(dataIn.bad)
    }finally{loading=false}
 }
 async function replaceImage(){
    const q=chosen();if(!q||q.kind!=='image'||q.locked||loading)return;
    loading=true;
    try{
       const data=await call('toolImage',{replace:true,room:1},'正在替换图层');if(!data)return;
       if(data.bad.length)return Studio.showBad(data.bad);
       const [pic]=data.good;await decode([pic]);
       if(!editing()||chosen()!==q){await collect();return}
       const k=Math.max(q.w/pic.width,q.h/pic.height);
       checkpoint();
       q.asset=pic.id;q.name=pic.name;q.w=clamp(pic.width*k,.1,999999);q.h=clamp(pic.height*k,.1,999999);
       refresh();
       await collect();
       toast(pic.reduced?'已替换，图层等比缩至长边 4096 像素':'图片已替换，已保留位置、方向和色彩设置')
    }finally{loading=false}
 }
 function create(kind){
    if(!checkRoom())return;
    checkpoint();let q=layer(kind);
    if(kind==='text'){
       Object.assign(q,{text:'双击编辑标题',color:doc.items.length?'#ffffff':'#123c39',font:fonts[0][0],size:Math.max(1,Math.round(Math.min(doc.width*.111,doc.height*.132))),
          bold:true,stroke:0,outline:'#102d30',shadow:!!doc.items.length,align:'center',spacing:0,line:1.2})
    }else Object.assign(q,{color:'#103f40',corner:0});
    doc.items.push(q);sel=q.id;refresh();
    if(kind==='text')focusText()
 }
 function stack(){
    let box=$('#cvStack'),scroll=box.scrollTop;
    box.innerHTML=doc.items.length?doc.items.slice().reverse().map(q=>{
      const name=q.kind==='text'?q.text.trim()||'空白文字':q.name;
      let thumb=q.kind==='image'?'<img alt="" src="'+pics.get(q.asset).src+'">':q.kind==='rect'?`<i style="background:${q.color}"></i>`:I('type');
      return `<div class="cvLayer ${sel===q.id?'active':''} ${q.hidden?'mutedLayer':''}" data-cvlayer="${q.id}" draggable="true">
        <button class="cvChooseLayer" type="button" data-a="cvSelect" data-v="${q.id}" title="${esc(name)}">${I('grip-vertical')}<span class="cvThumb">${thumb}</span><span class="ellipsis">${esc(name)}</span></button>
        ${icon('cvVisibility',q.hidden?'eye-off':'eye',q.hidden?'显示图层':'隐藏图层',q.id)}
        ${icon('cvLock',q.locked?'lock':'lock-open',q.locked?'解除锁定':'锁定图层',q.id)}</div>`
    }).join(''):'<div class="cvStackBlank">'+I('layers-3')+'还没有图层<br><small>上方的图层会覆盖下方的图层</small></div>';
    box.scrollTop=scroll;
    const idx=doc.items.indexOf(chosen()),disabled=idx<0||chosen()?.locked;
    $('#cvLayerActions').innerHTML=icon('cvOrder','arrow-up','上移一层','1',disabled||idx===doc.items.length-1)+icon('cvOrder','arrow-down','下移一层','-1',disabled||!idx)+icon('cvDuplicate','copy','复制图层  Ctrl+D','',idx<0||!available())+icon('cvDelete','trash-2','删除图层  Delete','',disabled)
 }
 function modify(fn,all=false){
    let q=chosen();if(!q||q.locked)return;
    checkpoint();fn(q);
    if(all)refresh();
    else {paint();stack();properties(true);buttons()}
 }
 function setIndex(id,target){
    const idx=doc.items.findIndex(x=>x.id===id);
    if(idx<0||idx===target||target<0||target>=doc.items.length||doc.items[idx].locked)return;
    checkpoint();sel=id;const [q]=doc.items.splice(idx,1);doc.items.splice(target,0,q);refresh()
 }
 function toggle(id,prop){
    let q=doc.items.find(x=>x.id===id);if(!q)return;
    checkpoint();q[prop]=!q[prop];sel=id;refresh()
 }
 function duplicate(){
    let item=chosen();if(!item||!checkRoom())return;
    checkpoint();let n={...item,id:newId(),x:item.x+doc.width*.018,y:item.y+doc.width*.018,hidden:false,locked:false};
    if(n.kind!=='text')n.name=n.name.slice(0,490)+' 副本';
    let idx=doc.items.indexOf(item);doc.items.splice(idx+1,0,n);sel=n.id;refresh()
 }
 function remove(){
    let item=chosen();if(!item||item.locked)return;
    checkpoint();let idx=doc.items.indexOf(item);
    doc.items.splice(idx,1);sel=(doc.items[idx]||doc.items[idx-1])?.id||'';refresh()
 }
 function properties(keepScroll=false){
   const box=$('#cvProps'),q=chosen(),scroll=box.scrollTop;
   if(!q){
      box.innerHTML=`<div class="cvHelp"><span class="tile">${I('mouse-pointer-2')}</span><h3>${doc.items.length?'选择一个图层':'从一张底图开始'}</h3><p>${doc.items.length?'点击画布元素或下方图层来编辑。':'选好画布比例，再添加图片或文字。'}</p></div>`;
      return
   }
   const val=k=>Math.round(k==='opacity'?q[k]*100:q[k]*100)/ (k==='opacity'?1:100);
   const number=(key,label,min,max,step='any')=>`<label class="cvNum"><span>${esc(label)}</span><input aria-label="${esc(label)}" data-cv="${key}" type="number" min="${min}" max="${max}" step="${step}" value="${val(key)}"></label>`;
   const range=(key,label,min,max)=>`<label class="cvSlider"><span>${label}</span><input type="range" data-cv="${key}" min="${min}" max="${max}" value="${val(key)}" step="1"><output>${val(key)}%</output></label>`;
   const color=(key,label)=>`<label class="cvColor">${label}<input title="${label}" type="color" data-cv="${key}" value="${q[key]}"></label>`;
   const option=(key,icon,title)=>button('cvToggle',icon,title,key,'sm '+(q[key]?'cvOn':''));
   const align=(key,txt)=>B('cvAlign','align-'+key,'','icon '+(q.align===key?'cvOn':''),key,txt);
   let body='';
   if(q.kind==='image'){
      body=`<div class="cvActions">${button('cvFit','expand','铺满','fill','sm')}${button('cvFit','shrink','完整显示','fit','sm')}${option('flip','flip-horizontal','翻转')}</div>
      <div class="cvSliders">${range('brightness','亮度',0,200)}${range('contrast','对比度',0,200)}${range('saturation','饱和度',0,250)}</div>`
   }else if(q.kind==='text'){
      body=`<textarea id="cvCopy" data-cv="text" rows="2" maxlength="3000" placeholder="输入封面文字，按回车换行">${esc(q.text)}</textarea>
      <div class="cvFontline"><select title="字体" data-cv="font">${options(fonts,q.font)}</select>${number('size','字号',1,4000)}${color('color','字色')}</div>
      <div class="cvActions">${option('bold','bold','加粗')}${option('shadow','','阴影')}<span class="gap"></span>${align('left','左对齐')}${align('center','居中对齐')}${align('right','右对齐')}</div>
      <div class="cvTextMore">${number('stroke','描边',0,128)}${color('outline','边色')}${number('spacing','字距',-20,150)}</div>`
   }else body=`<div class="cvRect">${color('color','填充颜色')}${number('corner','圆角',0,512)} </div>`;
   const lock=q.locked?button('cvLock','lock-open','解锁后编辑',q.id,'sm'):q.kind==='image'?'<div class="line">'+button('cvReplace','repeat-2','替换图片','','sm')+button('cvReset','rotate-ccw','重置色彩','','basic sm')+'</div>':'';
   box.innerHTML=`<div class="cvPropTitle row"><h3>${names[q.kind]}属性</h3>${lock}</div>
     <fieldset ${q.locked?'disabled':''} class="cvFields">
      ${body}${range('opacity','不透明度',0,100)}
      <div class="cvMotion">${number('rot','角度 °',-360,360)}${button('cvCenter','focus','居中','','sm')}${button('cvTurn','rotate-cw','转 90°','','sm')}</div>
      <div class="cvCoords">${number('x','中心 X',-999999,999999)}${number('y','中心 Y',-999999,999999)}${q.kind!=='text'?number('w','宽度',.1,999999)+number('h','高度',.1,999999):''}</div>
      ${q.kind==='image'?'<small>宽高等比联动</small>':''}
     </fieldset>`;
   box.scrollTop=keepScroll?scroll:0
 }
 function field(el,commit){
    let key=el.dataset.cv,q=chosen();if(!q||q.locked||!key)return;
    let v=el.value;
    const number=el.type==='number';
    if(number||el.type==='range'){
       if(v===''||!Number.isFinite(+v)){
          if(commit)el.value=Math.round(q[key]*100)/100;
          return
       }
       if(!commit&&(+v<+el.min||+v>+el.max))return;
       v=clamp(+v,+el.min,+el.max);
       if(commit)el.value=v;
       if(el.type==='range')el.nextElementSibling.textContent=v+'%';
       if(key==='opacity')v/=100
    }
    if(q[key]!==v){
       checkpoint(el);
       if((key==='w'||key==='h')&&q.kind==='image'){
          const other=key==='w'?'h':'w';
          q[other]=clamp(q[other]*v/q[key],.1,999999);$('[data-cv="'+other+'"]').value=Math.round(q[other]*100)/100
       }
       q[key]=v;
       paint();buttons();
       if(key==='text'){
          const s=$('.cvLayer.active .ellipsis');if(s){s.textContent=v.trim()||'空白文字';s.parentElement.title=s.textContent}
       }else if(key==='color'&&q.kind==='rect')$('.cvLayer.active .cvThumb i').style.background=v;
    }
    if(commit)lastField=null
 }
 function settings(){
    const key=doc.width+'x'+doc.height;
    $('#cvSize').innerHTML=options(sizes,sizes.some(x=>x[0]===key)?key:'custom');
    if($('#cvSize').value==='custom')$('#cvSize option:checked').textContent='自定义 · '+measure(doc.width,doc.height);
    $('#cvBg').value=doc.bg;$('#cvClear').checked=doc.transparent
 }
 function validSize(w,h){return [w,h].every(x=>Number.isInteger(x)&&x>=16&&x<=8192)&&w*h<=24000000}
 function resize(w,h){
    if(!validSize(w,h))return toast('每边 16 至 8192 像素，画布最多 2400 万像素');
    if(w===doc.width&&h===doc.height)return;
    checkpoint();
    const sx=w/doc.width,sy=h/doc.height,k=Math.min(sx,sy);
    for(let q of doc.items){
       q.x=clamp(q.x*sx,-999999,999999);q.y=clamp(q.y*sy,-999999,999999);
       q.w=clamp(q.w*k,.1,999999);q.h=clamp(q.h*k,.1,999999);
       if(q.kind==='text'){q.size=clamp(q.size*k,1,4000);q.stroke=clamp(q.stroke*k,0,128);q.spacing=clamp(q.spacing*k,-20,150)}
       if(q.kind==='rect')q.corner=clamp(q.corner*k,0,512)
    }
    doc.width=w;doc.height=h;refresh(true)
 }
 function dimensions(w,h){
    return `<div class="two cvDims"><label class="field">宽度（像素）<input type="number" id="cvW" value="${w}" min="16" max="8192" required></label><label class="field">高度（像素）<input type="number" id="cvH" value="${h}" min="16" max="8192" required></label></div>`
 }
 function custom(){
    modal('自定义画布',dimensions(doc.width,doc.height)+'<div class="note mt">每边 16 至 8192 像素，最多 2400 万像素。修改比例后可以重新调整底图的铺满方式。</div>',
      '<span class="gap"></span>'+B('close','','取消')+B('cvResize','','应用','primary'),438)
 }
 function outputForm(){
    const presets=[['native','当前画布 · '+measure(doc.width,doc.height)]];
    for(let edge of [3840,2560,1920,1280,1080,720]){
       let k=edge/Math.max(doc.width,doc.height),w=Math.round(doc.width*k),h=Math.round(doc.height*k);
       if(validSize(w,h)&&(w!==doc.width||h!==doc.height))presets.push([w+'x'+h,(edge===3840?'4K 长边 · ':'')+measure(w,h)])
    }
    presets.push(['custom','自定义宽高']);
    const fmts=[['png','PNG · 无损'],['jpg','JPG · 高质量'],['webp','WebP · 无损'],['tiff','TIFF · 无损'],['bmp','BMP']];
    const roles=['横屏封面','竖屏封面','封面','配图'];
    let ratio=doc.width/doc.height,defRole=ratio>1.2?'横屏封面':ratio<.92?'竖屏封面':'封面';
    const d=modal('导出封面',`<div class="column cvExportOptions">
       <div class="cvMini"><canvas id="cvPreview"></canvas></div>
       <div class="cvExportRow"><label class="field">图片格式<select id="cvFormat">${options(fmts,'png')}</select></label>
       <label class="field">导出分辨率<select id="cvRes">${options(presets,'native')}</select></label></div>
       <div id="cvCustom" hidden>${dimensions(doc.width,doc.height)}</div>
       <label class="field" id="cvJpegBox" hidden>JPG 质量（1 至 100）<input id="cvJpeg" type="number" value="97" min="1" max="100" required></label>
       ${db?.config?`<div class="cvExportRow cvLibrarySettings"><label class="field">入库用途<select id="cvRole">${options(roles.map(v=>[v,v]),defRole)}</select></label>
       ${db.groups.length?`<label class="field">入库分组${MediaGroups.targetSelect('cv-group')}</label>`:''}</div>`:''}
       <div class="note" id="cvExportTip"></div>
       </div>`,'<span class="sub gap" id="cvResultSize"></span>'+(db?.config?B('cvRender','folder-input','存入素材库','','library'):'')+B('cvRender','download','保存到电脑','primary','file'),555,'','cvExportDialog');
    function onSize(){
       let sel=$('#cvRes').value;$('#cvCustom').hidden=sel!=='custom';
       const [w,h]=sel==='native'?[doc.width,doc.height]:sel==='custom'?[+$('#cvW').value,+$('#cvH').value]:sel.split('x').map(Number);
       if(sel!=='custom'){$('#cvW').value=w;$('#cvH').value=h}
       const ok=validSize(w,h),fmt=$('#cvFormat').value,opaque=['jpg','bmp'].includes(fmt);
       $$('#cvExportDialog [data-a=cvRender]').forEach(b=>b.disabled=!ok);
       $('#cvJpegBox').hidden=fmt!=='jpg';
       $('#cvResultSize').textContent=ok?measure(w,h)+' px':'';
       $('#cvExportTip').textContent=ok?
          [doc.transparent?(opaque?'透明区域填充为白色。':'保留透明背景。'):'',Math.abs(w/h/ratio-1)>.002?'宽高比例不同，将等比居中并留边。':'','导出会合并可见图层，保存工程可保留分层。'].join(''):
          '每边应为 16 至 8192 的整数，最多 2400 万像素。';
       if(ok){
          let k=Math.min(430/w,156/h);
          const cv=$('#cvPreview');cv.width=Math.round(w*k);cv.height=Math.round(h*k);
          const ctx=cv.getContext('2d');if(opaque){ctx.fillStyle='white';ctx.fillRect(0,0,cv.width,cv.height)}
          const mini=renderCanvas(cv.width,cv.height);ctx.drawImage(mini,0,0);mini.width=mini.height=0
       }
    }
    for(let el of $$('#cvFormat,#cvRes,#cvW,#cvH',d))el.oninput=onSize;
    onSize()
 }
 function renderCanvas(w,h){
    const g=new Konva.Group();
    let k=Math.min(w/doc.width,h/doc.height),x=(w-doc.width*k)/2,y=(h-doc.height*k)/2;
    if(!doc.transparent)g.add(new Konva.Rect({x:0,y:0,width:w,height:h,fill:doc.bg}));
    g.add(scene(false,x,y,k));
    const result=g.toCanvas({x:0,y:0,width:w,height:h,pixelRatio:1,imageSmoothingEnabled:true});
    g.destroy();return result
 }
 async function renderOutput(target,b,d){
    if(loading||pending.size)return;
    const w=+$('#cvW').value,h=+$('#cvH').value,fmt=$('#cvFormat').value;
    if(!validSize(w,h))return toast('请检查导出分辨率');
    if(fmt==='jpg'&&!$('#cvJpeg').reportValidity())return;
    const quality=fmt==='jpg'?+$('#cvJpeg').value:null,role=$('#cvRole')?.value,toLibrary=target==='library';
    loading=true;
    const actions=$$('button',d);actions.forEach(el=>el.disabled=true);b.classList.add('cvBusy');
    try{
       await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
       const canvas=renderCanvas(w,h);
       const png=canvas.toDataURL('image/png').split(',')[1];canvas.width=canvas.height=0;
       if(!png)throw Error('可用内存不足，请选择较小的导出分辨率。');
       const group=toLibrary&&$('#cv-group')?.value;
       const result=await call(toLibrary?'toolStore':'toolExport',{width:w,height:h,fmt,quality,role,png,groupIds:group?[group]:[]},'正在导出封面');
       if(!result)return;
       close(d);
       if(toLibrary){
          setDb(result.state);draw(true);toast(result.added?'封面已存入素材库':'库中已有相同图片，已复用原件')
       }else{
          const note=modal('封面已导出',`<div class="line mb">${tile('circle-check')}<div><h3>${fmt.toUpperCase()}　${measure(w,h)} px</h3><small>${bytes(result.size)}</small></div></div><div class="note break">${esc(result.path)}</div>`,
             `<span class="gap"></span>${B('cvLocate','folder-open','查看文件','',result.result)}${B('close','','完成','primary')}`,486,'','cvDone');
          $('[data-a=close].primary',note).focus()
       }
    }finally{actions.forEach(el=>el.disabled=false);b.classList.remove('cvBusy');loading=false}
 }
 function mount(area){
    area.innerHTML=`<div class="cvTools"><h1>封面制作</h1>
        <div class="line">${button('cvNew','file-plus-2','新建','','basic')}${button('cvOpen','folder-open','打开工程','','basic')}${button('cvSave','save','保存工程','','basic')}</div>
        <i></i><div class="line">${button('cvImage','image-plus','添加图片')}${db?.config?button('studioLibrary','layers','从库中选','cover'):''}${button('cvText','type','文字')}${button('cvRect','rectangle-horizontal','色块')}</div>
        <span class="gap"></span><div class="line">${icon('cvUndo','undo-2','撤销  Ctrl+Z')}${icon('cvRedo','redo-2','重做  Ctrl+Y')}</div><i></i>${button('cvExport','download','导出封面','','primary')}
      </div>
      <div class="cvLayout"><section class="cvBoard">
        <div class="cvToolbar"><span class="cvSizeLabel">画布</span><select title="画布比例与尺寸" id="cvSize"></select>${icon('cvDimensions','pencil-ruler','自定义尺寸')}${icon('cvSwap','arrow-left-right','交换画布宽高')}
           <span class="gap"></span><label class="cvColor">背景<input id="cvBg" type="color" title="背景颜色"></label>
           <label class="line"><input id="cvClear" type="checkbox">透明背景</label></div>
        <div id="cvView"><div id="cvPaper"></div><div id="cvCanvas"></div>
          <div id="cvEmpty"><span class="tile">${I('image-plus')}</span><b>拖入图片开始制作</b>
          <div class="line">${button('cvImage','plus','选择图片','','primary')}${button('cvText','type','添加文字')}</div></div>
        </div>
        <div class="cvFoot"><span id="cvTitle" class="ellipsis"></span><span id="cvScale"></span><span class="ellipsis cvHint">方向键微调 · 按住 Shift 加速</span></div>
      </section>
      <section class="cvPanel"><div id="cvProps"></div>
        <div class="cvLayerBox"><div class="row"><div class="line"><h3>图层</h3><small id="cvCount"></small></div><div class="line" id="cvLayerActions"></div></div>
        <div id="cvStack" class="layerStack"></div><small class="cvLayerTip">${I('grip-vertical')} 拖动图层排序</small></div>
      </section></div>`;
    stage=new Konva.Stage({container:'cvCanvas',width:1,height:1});
    art=new Konva.Layer();handles=new Konva.Layer();stage.add(art);stage.add(handles);
    trans=new Konva.Transformer({borderStroke:'#19a787',borderStrokeWidth:1.5,anchorFill:'#ffffff',anchorStroke:'#087760',anchorStrokeWidth:1.5,anchorCornerRadius:2,anchorSize:9,
       flipEnabled:false,ignoreStroke:true,rotateAnchorOffset:24,rotationSnaps:[0,90,180,270],rotationSnapTolerance:3,
       boundBoxFunc:(a,b)=>Math.abs(b.width)<5||Math.abs(b.height)<5||Math.abs(b.width)>50000||Math.abs(b.height)>50000?a:b});
    handles.add(trans);stage.on('mousedown touchstart',e=>{if(e.target===stage)selectLayer('')});
    $('#cvSize').onchange=e=>{let v=e.target.value;if(v==='custom'){settings();custom()}else resize(...v.split('x').map(Number))};
    $('#cvBg').oninput=e=>{checkpoint(e.target);doc.bg=e.target.value;doc.transparent=false;$('#cvClear').checked=false;paint();buttons()};
    $('#cvBg').onchange=()=>{lastField=null};
    $('#cvClear').onchange=e=>{checkpoint();doc.transparent=e.target.checked;paint();buttons()};
    area.oninput=e=>{if(e.target.dataset.cv)field(e.target,false)};
    area.onchange=e=>{if(e.target.dataset.cv)field(e.target,true)};
    const list=$('#cvStack');
    list.ondragstart=e=>{
       let row=e.target.closest('[data-cvlayer]');if(!row)return;
       const item=doc.items.find(v=>v.id===row.dataset.cvlayer);
       if(!item||item.locked){e.preventDefault();return}
       dragId=item.id;e.dataTransfer.setData('text/plain',dragId);e.dataTransfer.effectAllowed='move';row.classList.add('cvDragging')
    };
    const clearTargets=()=>{for(let n of $$('.cvTarget'))n.classList.remove('cvTarget')};
    list.ondragover=e=>{
       if(!dragId)return;e.preventDefault();e.dataTransfer.dropEffect='move';
       const row=e.target.closest('[data-cvlayer]');clearTargets();
       if(row&&row.dataset.cvlayer!==dragId)row.classList.add('cvTarget')
    };
    list.ondrop=e=>{
       if(!dragId)return;e.preventDefault();let id=dragId;dragId='';clearTargets();
       $('.cvDragging')?.classList.remove('cvDragging');
       const row=e.target.closest('[data-cvlayer]');if(!row)return;
       setIndex(id,doc.items.findIndex(v=>v.id===row.dataset.cvlayer))
    };
    list.ondragend=()=>{dragId='';clearTargets();$('.cvDragging')?.classList.remove('cvDragging')};
    observer=new ResizeObserver(()=>fit());observer.observe($('#cvView'));refresh(true)
 }
 function unmount(){
    if(!stage)return;
    const area=$('#studioArea');area.oninput=area.onchange=null;
    observer.disconnect();trans.nodes([]);stage.destroy();nodes.clear();
    stage=observer=art=handles=trans=frame=null;dragId='';lastField=null
 }
 Object.assign(A,{
    cvNew:()=>permit('新建一张封面？',()=>{adopt(blank(),'未命名封面')}),
    cvOpen:()=>permit('打开另一份工程？',open),cvSave:save,cvImage:()=>add(),cvReplace:replaceImage,cvText:()=>create('text'),cvRect:()=>create('rect'),
    cvUndo:()=>undo(true),cvRedo:()=>undo(false),cvExport:outputForm,cvRender:renderOutput,cvLocate:result=>call('toolShow',{result}),
    cvSwap:()=>resize(doc.height,doc.width),cvDimensions:custom,
    cvResize:(v,b,d)=>{let w=+$('#cvW').value,h=+$('#cvH').value;if(!validSize(w,h))return toast('请检查画布尺寸');close(d);resize(w,h)},
    cvSelect:selectLayer,cvOrder:s=>setIndex(sel,doc.items.indexOf(chosen())+Number(s)),
    cvVisibility:id=>toggle(id,'hidden'),cvLock:id=>toggle(id,'locked'),cvDuplicate:duplicate,cvDelete:remove,
    cvToggle:key=>modify(q=>{if(['bold','shadow','flip'].includes(key))q[key]=!q[key]}),
    cvAlign:key=>modify(q=>q.align=key),cvTurn:()=>modify(q=>q.rot=angle(q.rot+90)),
    cvFit:mode=>modify(q=>place(q,mode)),cvReset:()=>modify(q=>Object.assign(q,{brightness:100,contrast:100,saturation:100})),
    cvCenter:()=>modify(q=>{q.x=doc.width/2;q.y=doc.height/2})
 });
 document.addEventListener('keydown',e=>{
    if(!editing()||!topmost()||e.isComposing||pending.size||loading||e.altKey)return;
    const key=e.key.toLowerCase();
    if(e.ctrlKey&&key==='s'){e.preventDefault();save().catch(err);return}
    if(e.target.matches('input,select,textarea,[contenteditable=true]'))return;
    if(e.ctrlKey&&['z','y','d'].includes(key)){
       e.preventDefault();if(key==='d')duplicate();else undo(key==='z'&&!e.shiftKey);return
    }
    const q=chosen();if(!q||q.locked||e.ctrlKey)return;
    if(key==='delete'||key==='backspace'){e.preventDefault();remove();return}
    const delta={arrowup:[0,-1],arrowdown:[0,1],arrowleft:[-1,0],arrowright:[1,0]}[key];
    if(!delta)return;
    e.preventDefault();checkpoint('nudge');
    const by=e.shiftKey?10:1;
    q.x=clamp(q.x+delta[0]*by,-999999,999999);q.y=clamp(q.y+delta[1]*by,-999999,999999);
    paint();properties(true);buttons()
 });
 document.addEventListener('keyup',e=>{if(lastField==='nudge'&&e.key.startsWith('Arrow'))lastField=null});
 return {mount,unmount,add,available}
})();
