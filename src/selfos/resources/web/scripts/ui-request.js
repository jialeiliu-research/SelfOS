(function(window){
  'use strict';
  window.selfosUI.register('request',()=>{
    let nativeFetch=null,wrappedFetch=null,generation=0;
    let shared=null;const owners=new Set();
    const aborted=()=>new DOMException('Count request canceled','AbortError');
    function cancelShared(){
      shared=null;for(const consumer of [...owners])consumer.cancel();
    }
    function counts(options){
      if(options.signal?.aborted)return Promise.reject(aborted());
      return new Promise((resolve,reject)=>{
        const start=!shared,flight=shared||(shared={controller:new AbortController(),consumers:new Set(),settled:false});
        const done=()=>{options.signal?.removeEventListener('abort',consumer.cancel);flight.consumers.delete(consumer);owners.delete(consumer);};
        let bodyCancel=null;
        const consumer={cancel(){if(bodyCancel)bodyCancel();else{done();reject(aborted());}if(!flight.consumers.size){if(shared===flight)shared=null;flight.controller.abort();}},
          finish(response,error){
            if(error){done();reject(error);return;}
            try{
              const copy=response.clone();
              if(!copy.body){done();resolve(copy);return;}
              const reader=copy.body.getReader();let stopped=false;
              const body=new ReadableStream({
                start(controller){bodyCancel=()=>{if(stopped)return;stopped=true;controller.error(aborted());done();reader.cancel().catch(()=>{});};},
                async pull(controller){try{const next=await reader.read();if(stopped)return;if(next.done){stopped=true;controller.close();done();}else controller.enqueue(next.value);}catch(cause){if(!stopped){stopped=true;controller.error(cause);done();}}},
                cancel(reason){if(stopped)return;stopped=true;done();return reader.cancel(reason);}
              });
              const owned=new Response(body,{status:copy.status,statusText:copy.statusText,headers:copy.headers});
              function metadata(target){
                for(const name of ['url','redirected','type'])Object.defineProperty(target,name,{value:response[name]});
                const clone=target.clone.bind(target);Object.defineProperty(target,'clone',{value:()=>metadata(clone())});
                return target;
              }
              resolve(metadata(owned));
            }catch(cause){done();reject(cause);}
          }};
        flight.consumers.add(consumer);owners.add(consumer);options.signal?.addEventListener('abort',consumer.cancel,{once:true});
        if(start){
          const finish=(response,error)=>{flight.settled=true;if(shared===flight)shared=null;for(const owner of [...flight.consumers])owner.finish(response,error);if(response?.body)response.body.cancel().catch(()=>{});};
          try{Promise.resolve(nativeFetch.call(window,'/__knowledge_summary__',{cache:'no-store',signal:flight.controller.signal})).then(response=>finish(response),error=>finish(null,error));}
          catch(error){finish(null,error);}
        }
      });
    }
    return {
      request(...args){return window.fetch(...args);},
      init(){
        nativeFetch=window.fetch;const mountedGeneration=++generation;
        wrappedFetch=async(...args)=>{
          const [url,provided]=args,options=provided||{};
          const method=String(options.method||(typeof Request!=='undefined'&&url instanceof Request?url.method:'GET')).toUpperCase();
          if(method!=='GET'&&method!=='HEAD')cancelShared();
          const admitted=url==='/__knowledge_summary__'&&options.cache==='no-store'&&
            Object.getPrototypeOf(options)===Object.prototype&&
            Object.keys(options).every(key=>key==='cache'||key==='signal');
          const response=await (admitted?counts(options):nativeFetch.apply(window,args));
          const signal=options.signal||args[0]?.signal;
          if(mountedGeneration===generation&&!signal?.aborted&&response.status===401&&!String(args[0]).includes('/auth/'))location.replace('/login');
          if(mountedGeneration===generation&&response.ok&&method!=='GET'&&method!=='HEAD'&&String(url).startsWith('/__knowledge_')){
            cancelShared();document.dispatchEvent(new Event('selfos-counts-invalidated'));
          }
          return response;
        };
        window.fetch=wrappedFetch;
      },
      teardown(){++generation;cancelShared();if(window.fetch===wrappedFetch)window.fetch=nativeFetch;}
    };
  },{dependencies:['locale']});
})(window);
