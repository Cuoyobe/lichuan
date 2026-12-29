'use strict';
// Networking and executable paths stay in the native client. Only render plain text here.
const Updates=(()=>{
 const labels={patch:'补丁更新',compatible:'兼容更新',major:'重大更新'};
 let info=null,release=null,verified=false;
 function draw(error='',retry='updates'){
   const old=$('#updateDialog');if(old)close(old);
   const ok=release?.kind==='current',major=release?.kind==='major',r=release;
   const system=info?`Windows ${info.build>=22000?'11':'10'} · ${info.build} · ${info.arch} · ${info.channel==='stable'?'稳定版':'其他渠道'}`:'Windows';
   let status=error?'无法完成更新':ok?'当前已是最新版本':verified?'安装包已通过校验':'发现新版本';
   if(error.startsWith('已取消更新'))status='已取消';
   let detail=error?error:ok?'没有需要安装的更新。':verified?'版本、SHA-256 和 cube 数字签名均已核对。':'更新清单的 cube 数字签名已通过校验。';
   if(ok&&!error&&info.version!==r.latest){
      status='当前版本高于公开发行版';detail='GitHub 最新稳定版为 '+r.latest+'，无需降级。'
   }
   let icon=error?'triangle-alert':ok?'circle-check':verified?'shield-check':'arrow-up';
   let current=info?`<span class="upLocal">当前版本 ${esc(info.version)}</span>`:'';
   let summary=`<div class="upStatus ${error?'upWarn':''}">${tile(icon)}
     <div><h3>${esc(status)}</h3><p>${esc(detail)}</p></div></div>
     <div class="upEnv">${current}<span>${esc(system)}</span></div>`;
   let actions=`<span class="gap"></span>${B('close','','关闭',ok&&!error?'primary':'')}`;
   if(!ok&&r){
     summary+=`<div class="upNotes"><div class="line">
       <h3>立传 ${esc(r.latest)}</h3>${pill(labels[r.kind])}<span class="gap"></span><small>完整安装包 · ${bytes(r.size)}</small></div>
       <ul>${r.notes.map(n=>`<li>${esc(n)}</li>`).join('')}</ul></div>`;
     if(major)summary+='<div class="note warn mb">这是跨主版本更新，建议先导出完整备份，确认常用素材和工程均已保存。</div>';
     if(verified){
       summary+=`<details class="upHash"><summary>查看 SHA-256</summary><code>${esc(r.sha256)}</code></details>
         <p class="upBackup">${db?'退出前会在当前库的 UpdateBackups 文件夹保存数据库快照。快照不含媒体文件。':'当前未打开素材库。'}安装时将关闭立传，请先保存工作，转换列表不会保留。</p>`
     }else summary+='<p class="upBackup">下载前会检查磁盘空间、目录权限、系统和依赖。下载完成后可选择何时安装。</p>';
     actions=`${db?B('export','folder-up','导出完整备份','sm'):''}<span class="gap"></span>${B('close','','稍后')}
       ${verified?B('installRelease','arrow-up','退出并安装','primary'):B('downloadRelease','download','下载并校验','primary')}`
   }
   if(error&&retry==='updates')actions+=B('updates','refresh-cw','重新检查','primary');
   if(!error&&ok)actions=B('updates','refresh-cw','重新检查')+actions;
   summary+='<div class="upSource">GitHub · Cuoyobe/lichuan<span>仅手动检查</span></div>';
   modal('检查更新',summary,actions,555,'upBody','updateDialog')
 }
 async function check(){
    info=null;release=null;verified=false;
    try{
      info=await call('updateInfo');
      release=await call('checkUpdate',{},'正在检查 GitHub 稳定版');
      verified=release.verified===true;
      draw()
    }catch(e){draw(e.message)}
 }
 async function download(){
    try{
      let done=await call('downloadUpdate',{},'正在检查安装条件');
      if(!done?.verified||done.version!==release.latest||done.sha256!==release.sha256)throw Error('未收到有效的安装包校验结果。');
      verified=true;draw()
    }catch(e){draw(e.message,'downloadRelease')}
 }
 async function install(){
    try{
      await call('installUpdate',{},'正在复核安装包和素材库')
    }catch(e){draw(e.message,'installRelease')}
 }
 return {check,download,install}
})();
Object.assign(A,{updates:Updates.check,downloadRelease:Updates.download,installRelease:Updates.install});
