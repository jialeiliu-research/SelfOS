(function(window){'use strict';
if(!window.selfosUI)return;
window.selfosUI.register('navigation',()=>{
let doc=null,observer=null,pending=null,timer=null,restoring=null;
const parents=new Map(),buttons=new Set();let opened=new Set();
const surfaces=()=>new Set(doc.querySelectorAll('dialog[open],.modal-backdrop.open'));
const close=node=>node.tagName==='DIALOG'?node.close():node.classList.remove('open');
const open=node=>node.tagName==='DIALOG'?node.showModal():node.classList.add('open');
function translate(){for(const button of buttons)window.selfosI18n.bindText(button,'onboarding.back');}
function capture(event){
 const target=event.target.closest?.('button,[data-selfos-action]');
 if(!target)return;
 if(target.classList.contains('selfos-dismiss')){const panel=target.closest('dialog,.modal-backdrop');if(panel)panel.dataset.selfosCloseIntent='dismiss';return;}
 if(target.dataset.selfosNavigation==='back'){
  event.preventDefault();event.stopImmediatePropagation();
  const child=target.closest('dialog,.modal-backdrop'),entry=parents.get(child);
  if(!entry?.parent?.isConnected)return;
  child.dataset.selfosCloseIntent='back';restoring=entry.parent;close(child);open(entry.parent);entry.focus?.focus();return;
 }
 const parent=target.closest('dialog[open],.modal-backdrop.open');
 if(!parent)return;
 pending={parent,focus:target};clearTimeout(timer);timer=setTimeout(()=>{pending=null;timer=null;},0);
}
function changed(){
 const current=surfaces();
 for(const child of current){
  if(opened.has(child))continue;
  child.dataset.selfosCloseIntent='';
  if(restoring===child){restoring=null;continue;}
  if(!pending||pending.parent===child){parents.delete(child);for(const button of child.querySelectorAll('[data-selfos-navigation="back"]')){buttons.delete(button);button.remove();}continue;}
  const entry=pending;parents.set(child,entry);pending=null;
  if(current.has(entry.parent))close(entry.parent);
  const holder=child.tagName==='DIALOG'?child:child.querySelector('.modal');
  if(!holder)continue;
  let button=holder.querySelector(':scope > [data-selfos-navigation="back"]');
  if(!button){button=doc.createElement('button');button.type='button';button.className='selfos-dialog-back';button.dataset.selfosNavigation='back';holder.prepend(button);buttons.add(button);window.selfosI18n.bindText(button,'onboarding.back');}
 }
 opened=surfaces();
}
function cancel(event){if(event.target.tagName==='DIALOG')event.target.dataset.selfosCloseIntent='dismiss';}
function escape(event){if(event.key!=='Escape'||doc.querySelector('dialog[open]'))return;const panel=[...doc.querySelectorAll('.modal-backdrop.open')].at(-1);if(panel){panel.dataset.selfosCloseIntent='dismiss';close(panel);event.preventDefault();}}
return {init(document){doc=document;opened=surfaces();doc.addEventListener('click',capture,true);doc.addEventListener('cancel',cancel,true);doc.addEventListener('keydown',escape);doc.addEventListener('selfos-language',translate);observer=new MutationObserver(changed);observer.observe(doc.body,{subtree:true,attributes:true,attributeFilter:['open','class']});},
teardown(){observer?.disconnect();clearTimeout(timer);doc?.removeEventListener('click',capture,true);doc?.removeEventListener('cancel',cancel,true);doc?.removeEventListener('keydown',escape);doc?.removeEventListener('selfos-language',translate);for(const button of buttons)button.remove();buttons.clear();parents.clear();pending=null;restoring=null;opened.clear();doc=null;}};
},{dependencies:['locale']});
})(window);
