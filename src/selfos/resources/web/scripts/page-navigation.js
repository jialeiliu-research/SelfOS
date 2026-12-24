(function(window,document) {
  'use strict';
  if(window.selfosPageNavigation||!window.selfosViewCache||!window.selfosUI)return;
  const cache=window.selfosViewCache.create();
  const valid=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
  const route=path=>path==='/'||path==='/life';
  const marker=(doc,key)=>doc.querySelector('meta[name="selfos-navigation-'+key+'"]')?.content;
  const signature=doc=>JSON.stringify([...doc.querySelectorAll('script')].map(node=>[node.getAttribute('src'),node.getAttribute('type'),node.getAttribute('data-selfos-module'),node.getAttribute('data-selfos-generation'),node.textContent]));
  let session=marker(document,'session'),revision=marker(document,'revision');
  let path=location.pathname,epoch=0,pending=null,started=false,channel=null;
  let scripts=null;
  function lifecycleCompatible() {
    return [...document.querySelectorAll('script')].every(node=>{
      if(node.getAttribute('src'))return false;
      const owner=node.getAttribute('data-selfos-module');
      if(!owner)return node.getAttribute('id')==='selfos-i18n'||node.getAttribute('data-selfos-helper')==='estimate-copy';
      if(node.getAttribute('data-selfos-generation')!=='1')return false;
      if(['runtime','bootstrap','view-cache','page-navigation'].includes(owner))return true;
      try{const api=window.selfosUI.module(owner);return ['auth','sparklines'].includes(owner)||(typeof api.init==='function'&&typeof api.teardown==='function');}catch(_){return false;}
    });
  }
  function clear(){cache.clear();++epoch;pending?.abort();pending=null;}
  function revoke(){clear();channel?.postMessage({type:'revoke'});}
  function connect(){
    if(channel||!window.BroadcastChannel)return;
    try{channel=new BroadcastChannel('selfos-navigation-auth-v1');
      channel.onmessage=event=>{if(event.data?.type==='revoke'){clear();document.documentElement.style.visibility='hidden';location.replace('/login');}};
    }catch(_){channel=null;}
  }
  function capture(){
    if(document.querySelector('dialog[open],.modal-backdrop.open'))return;
    cache.capture({path,session,revision,body:document.body,title:document.title,scroll:window.scrollY});
  }
  async function state(signal) {
    const response=await fetch('/__navigation_state__',{cache:'no-store',signal});
    if(signal.aborted)throw Error('Cancelled navigation state');
    if(response.status===401){clear();location.replace('/login');throw Error('unauthenticated');}
    if(!response.ok)throw Error('Navigation state unavailable');
    const value=await response.json();
    if(!valid(value.session_scope)||!valid(value.data_revision))throw Error('Invalid navigation identity');
    return value;
  }
  async function navigate(target,{pop=false,scroll=null}={}) {
    pending?.abort();const controller=new AbortController();pending=controller;const current=++epoch;
    if(!pop)history.replaceState({selfosNavigation:1,path,scroll:window.scrollY},'',path);
    capture();
    try {
      const fresh=await state(controller.signal);if(current!==epoch)return;
      if(fresh.session_scope!==session){clear();location.assign(target);return;}
      let snapshot=cache.restore(target,fresh.session_scope,fresh.data_revision);
      const restored=!!snapshot;
      if(!snapshot) {
        const response=await fetch(target,{cache:'no-store',signal:controller.signal});
        if(!response.ok)throw Error('Page unavailable');
        if(response.url&&new URL(response.url,location.origin).pathname!==target)throw Error('Redirected page');
        const html=await response.text();if(current!==epoch)return;
        const page=new DOMParser().parseFromString(html,'text/html');
        if(signature(page)!==scripts||marker(page,'session')!==fresh.session_scope||marker(page,'revision')!==fresh.data_revision)throw Error('Incompatible page');
        snapshot={body:page.body,title:page.title,scroll:0};
      }
      if(current!==epoch)return;
      // Script owners were registered by the initial document. Never run fetched scripts.
      for(const script of snapshot.body.querySelectorAll('script'))script.remove();
      for(const input of document.querySelectorAll('input[type="password"]')){input.value='';input.removeAttribute('value');}
      window.selfosUI.teardown();
      document.body.replaceWith(snapshot.body);document.title=snapshot.title;
      path=target;session=fresh.session_scope;revision=fresh.data_revision;
      if(!pop)history.pushState({selfosNavigation:1,path,scroll:scroll??snapshot.scroll},'',target);
      window.selfosNavigationRestoring=restored;
      try{window.selfosUI.init(document);}finally{window.selfosNavigationRestoring=false;}
      requestAnimationFrame(()=>{if(current===epoch)window.scrollTo(0,scroll??snapshot.scroll);});
    }catch(error){
      if(current!==epoch||controller.signal.aborted)return;
      clear();location.assign(target);
    }finally{if(pending===controller)pending=null;}
  }
  function click(event) {
    if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    const link=event.target.closest?.('a[href]');
    if(!link||!document.contains(link)||link.hasAttribute('download')||(link.target&&link.target!=='_self'))return;
    const url=new URL(link.href,location.origin);
    if(url.origin!==location.origin||url.search||url.hash||!route(url.pathname)||url.pathname===path)return;
    event.preventDefault();navigate(url.pathname);
  }
  function start(){
    if(started||!route(path))return;started=true;
    connect();
    if(!location.search&&valid(session)&&valid(revision)&&lifecycleCompatible()){
      scripts=signature(document);
      history.scrollRestoration='manual';history.replaceState({selfosNavigation:1,path,scroll:window.scrollY},'',path);
      document.addEventListener('click',click);
      window.addEventListener('popstate',event=>{
        if(!route(location.pathname)||location.search){clear();location.reload();return;}
        navigate(location.pathname,{pop:true,scroll:event.state?.selfosNavigation===1?event.state.scroll:0});
      });
    }
    window.addEventListener('pagehide',()=>{clear();channel?.close();channel=null;document.documentElement.style.visibility='hidden';});
    window.addEventListener('pageshow',async event=>{
      if(!event.persisted){document.documentElement.style.visibility='';return;}
      const controller=new AbortController();pending=controller;const current=++epoch;
      try{const fresh=await state(controller.signal);if(current!==epoch)return;
        if(fresh.session_scope!==session||fresh.data_revision!==revision){clear();location.reload();return;}
        connect();document.documentElement.style.visibility='';
      }catch(_){if(current===epoch){clear();location.reload();}}
    });
    document.addEventListener('selfos-navigation-invalidate',clear);
    document.addEventListener('click',event=>{const action=event.target.closest?.('[data-selfos-action]')?.dataset.selfosAction;if(action==='account.logout'||action==='account.save')clear();},true);
    document.addEventListener('submit',event=>{if(event.target.closest?.('#auth-change'))clear();},true);
    window.addEventListener('storage',clear);
  }
  window.selfosPageNavigation=Object.freeze({version:1,clear,revoke});
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})(window,document);
