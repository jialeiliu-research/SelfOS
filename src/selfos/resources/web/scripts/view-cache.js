(function(window) {
  'use strict';
  if(window.selfosViewCache)return;
  const identity=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
  const route=value=>value==='/'||value==='/life';
  function clone(body) {
    const copy=body.cloneNode(true);
    for(const input of copy.querySelectorAll('input[type="password"]')) {
      input.value='';input.removeAttribute('value');
    }
    return copy;
  }
  function create({maxBytes=4*1024*1024}={}) {
    if(!Number.isSafeInteger(maxBytes)||maxBytes<1)throw new Error('Invalid view cache capacity');
    const entries=new Map();let bytes=0,scope=null,revision=null;
    function clear(){entries.clear();bytes=0;scope=null;revision=null;}
    function compatible(session,dataRevision) {
      if(!identity(session)||!identity(dataRevision)){clear();return false;}
      if(scope!==null&&(scope!==session||revision!==dataRevision))clear();
      scope=session;revision=dataRevision;return true;
    }
    function remove(path){const old=entries.get(path);if(old){bytes-=old.bytes;entries.delete(path);}}
    function capture({path,session,revision:dataRevision,body,title='',scroll=0}) {
      if(!route(path)||!compatible(session,dataRevision)||!body?.cloneNode)return false;
      const copy=clone(body);
      const size=new TextEncoder().encode(copy.outerHTML+String(title)).length;
      if(size>maxBytes){clear();return false;}
      remove(path);
      while(entries.size>=2||bytes+size>maxBytes)remove(entries.keys().next().value);
      entries.set(path,{body:copy,title:String(title),scroll:Number.isFinite(scroll)?Math.max(0,scroll):0,bytes:size});
      bytes+=size;return true;
    }
    function restore(path,session,dataRevision) {
      if(!compatible(session,dataRevision)||!route(path))return null;
      const entry=entries.get(path);if(!entry)return null;
      entries.delete(path);entries.set(path,entry);
      return {body:clone(entry.body),title:entry.title,scroll:entry.scroll};
    }
    return Object.freeze({capture,restore,clear,get size(){return entries.size;},get bytes(){return bytes;}});
  }
  window.selfosViewCache=Object.freeze({version:1,create});
})(window);
