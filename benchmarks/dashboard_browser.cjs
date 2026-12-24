// Native Chromium/CDP against the authenticated synthetic loopback server.
const fs = require('node:fs');
const crypto = require('node:crypto');
(async () => {
  const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const info = await (await fetch(config.endpoint + '/json/version')).json();
  const ws = new WebSocket(info.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let seq = 0, loaded, documentRequest;
  const pending = new Map();
  const activeFetches=new Map(),fetches=[];let fetchErrors=0;
  const httpErrors=[];
  ws.onmessage = event => {
    const message = JSON.parse(event.data);
    if(message.method==='Network.requestWillBeSent'&&['Fetch','XHR'].includes(message.params.type)){
      activeFetches.set(message.params.requestId,message.params.request.url);fetches.push(message.params.request.url);
    }
    if(message.method==='Network.loadingFinished')activeFetches.delete(message.params.requestId);
    if(message.method==='Network.loadingFailed'&&activeFetches.delete(message.params.requestId))fetchErrors++;
    if(message.method==='Network.responseReceived'&&['Fetch','XHR'].includes(message.params.type)&&message.params.response.status>=400)httpErrors.push({url:message.params.response.url,status:message.params.response.status});
    if (message.method === 'Page.loadEventFired' && loaded) loaded();
    if (message.method === 'Network.responseReceived' && message.params.type === 'Document')
      documentRequest = message.params.requestId;
    if (message.id && pending.has(message.id)) {
      const [resolve, reject] = pending.get(message.id); pending.delete(message.id);
      message.error ? reject(Error(JSON.stringify(message.error))) : resolve(message.result);
    }
  };
  const call = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const id = ++seq; pending.set(id, [resolve, reject]);
    ws.send(JSON.stringify({id, method, params, sessionId}));
  });
  if (config.close) {
    const disconnected = new Promise(resolve => ws.addEventListener('close', resolve, {once: true}));
    await Promise.race([call('Browser.close'), disconnected, new Promise(resolve => setTimeout(resolve, 2000))]);
    ws.close(); process.exit(0);
  }
  const {browserContextId} = await call('Target.createBrowserContext');
  const {targetId} = await call('Target.createTarget', {url: 'about:blank', browserContextId});
  const {sessionId} = await call('Target.attachToTarget', {targetId, flatten: true});
  const command = (method, params) => call(method, params, sessionId);
  await command('Page.enable'); await command('Network.enable'); await command('Runtime.enable');
  await command('Network.setCacheDisabled', {cacheDisabled: true});
  await command('Emulation.setDeviceMetricsOverride', {width: 1280, height: 900, deviceScaleFactor: 1, mobile: false});
  await command('Network.setCookie', {name: 'selfos_session', value: config.token, url: config.origin, httpOnly: true, sameSite: 'Strict'});
  const evaluate = async expression => {
    const result = await command('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true});
    if (result.exceptionDetails) throw Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const navigate = async (action, path) => {
    activeFetches.clear();fetches.length=0;fetchErrors=0;httpErrors.length=0;
    const completion = new Promise(resolve => { loaded = resolve; });
    await action();
    await Promise.race([completion, new Promise((_, reject) => setTimeout(() => reject(Error('navigation timeout')), 30000))]);
    const metrics = await evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => { const n=performance.getEntriesByType("navigation")[0]; resolve({path:location.pathname,ready_ms:performance.now(),response_ms:n.responseEnd-n.requestStart,dom_content_loaded_ms:n.domContentLoadedEventEnd,load_ms:n.loadEventEnd,paint:performance.getEntriesByType("paint").map(p=>({name:p.name,start_ms:p.startTime}))}); })))');
    if (metrics.path !== path) throw Error('Wrong navigation: ' + JSON.stringify(metrics));
    if (!await evaluate('!!document.querySelector("a.knowledge-overall, .selfos-page-back")')) throw Error('Protected dashboard did not render');
    const waitFor=async predicate=>{const end=Date.now()+30000;while(Date.now()<end){if(await predicate())return;await new Promise(resolve=>setTimeout(resolve,10));}throw Error('readiness timeout: '+path+' active='+JSON.stringify([...activeFetches]));};
    await waitFor(()=>evaluate(path==='/life'?'!!document.querySelector(".life-grid, #dimension-cards")':
      'document.getElementById("knowledge-connection-dot").classList.contains("ready") && !selfosUI.module("knowledge").busy() && document.getElementById("kb-list").children.length>0'));
    metrics.visible_ready_ms=await evaluate('performance.now()');
    await waitFor(async()=>activeFetches.size===0);
    metrics.network_idle_ms=await evaluate('performance.now()');metrics.fetch_count=fetches.length;metrics.fetch_urls=[...fetches];metrics.fetch_errors=fetchErrors;
    if(fetchErrors)throw Error('Fetch failures in navigation');
    if(httpErrors.length)throw Error('HTTP failures: '+JSON.stringify(httpErrors));
    metrics.data_snapshot=await evaluate(path==='/life'?
      'Array.from(document.querySelectorAll("[data-score]")).map(n=>({key:n.dataset.key,score:n.dataset.score}))':
      '({counts:["cards","lessons","personal_facts","preferences","history"].map(k=>document.getElementById("knowledge-count-"+k).textContent),records:Array.from(document.querySelectorAll("#kb-list [data-record-id]")).map(n=>n.dataset.recordId),status:document.getElementById("kb-status").textContent})');
    const body = await command('Network.getResponseBody', {requestId: documentRequest});
    metrics.response_sha256 = crypto.createHash('sha256').update(Buffer.from(body.body, body.base64Encoded ? 'base64' : 'utf8')).digest('hex');
    return metrics;
  };
  const result = {};
  result.home = await navigate(() => command('Page.navigate', {url: config.origin + '/'}), '/');
  result['overall-detail'] = await navigate(() => evaluate('document.querySelector("a.knowledge-overall").click()'), '/life');
  if (!await evaluate('document.querySelector(".life-grid, #dimension-cards") !== null')) throw Error('Missing life cards');
  result['back-home'] = await navigate(() => evaluate('document.querySelector(".selfos-page-back").click()'), '/');
  result['refresh-home'] = await navigate(() => command('Page.reload', {ignoreCache: true}), '/');
  // Browser history is a separate functional check, outside the timing table.
  await navigate(() => evaluate('history.back()'), '/life');
  await navigate(() => evaluate('history.forward()'), '/');
  result.history_back_forward = true;
  result.openings={};
  const opened=async(name,action,ready,close,snapshot)=>{
    const before=fetches.length,errorsBefore=httpErrors.length,failedBefore=fetchErrors,started=await evaluate('performance.now()');await evaluate(action);
    const deadline=Date.now()+30000;while(!await evaluate(ready)){if(Date.now()>deadline)throw Error('Opening timeout: '+name);await new Promise(resolve=>setTimeout(resolve,10));}
    if(httpErrors.length!==errorsBefore||fetchErrors!==failedBefore)throw Error('Opening request failure: '+name+' '+JSON.stringify(httpErrors));
    result.openings[name]={ready_ms:(await evaluate('performance.now()'))-started,fetch_count:fetches.length-before,data_snapshot:await evaluate(snapshot)};
    await evaluate(close);
  };
  await opened('quality','document.querySelector("#knowledge-quality details").open=true',
    '!selfosUI.module("quality").busy() && document.querySelector("#quality-content article")!==null && document.getElementById("quality-status").textContent===""',
    'document.querySelector("#knowledge-quality details").open=false','document.getElementById("quality-content").textContent');
  await opened('chat','selfosUI.module("chat").open()',
    'document.getElementById("chat-project").options.length>'+ (config.records?1:0) +' && document.getElementById("chat-project").getAttribute("aria-busy")!=="true" && (!document.getElementById("chat-context-status") || document.getElementById("chat-context-status").textContent==="")',
    'selfosUI.module("chat").toggle()','Array.from(document.getElementById("chat-project").options).map(n=>({id:n.value,title:n.textContent}))');
  await opened('settings','selfosUI.module("import-settings").open()',
    'document.getElementById("knowledge-settings").open && !selfosUI.module("import-settings").busy() && document.getElementById("workload-limit").value!==""',
    'selfosUI.module("import-settings").close()','({limit:document.getElementById("workload-limit").value,detail:document.getElementById("knowledge-detail").value,domains:Array.from(document.querySelectorAll("#knowledge-domains input:checked")).map(n=>n.value)})');
  await opened('staging','selfosUI.module("staging").open()',
    '!selfosUI.module("staging").busy() && !document.getElementById("staging-apply-btn").disabled',
    'selfosUI.module("staging").close()','Array.from(document.querySelectorAll(".staging-file-item")).map(n=>n.dataset.filename)');
  fs.writeFileSync(config.output, JSON.stringify(result, null, 2));
  await call('Target.disposeBrowserContext', {browserContextId});
  ws.close(); process.exit(0);
})().catch(error => { console.error(error); process.exit(1); });
setTimeout(() => { console.error('CDP harness deadline'); process.exit(2); }, 180000);
