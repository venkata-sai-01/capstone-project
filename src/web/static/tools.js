(() => {
    const byId = id => document.getElementById(id);
    const dialog = byId('toolsDialog'), body = byId('toolContent');
    const messages = [];
    const t = text => window.trafficText?.(text) || text;
    function notify(text) {
        if (!text || messages[0]?.text === text) return;
        messages.unshift({text, time:new Date().toLocaleTimeString()});
        messages.length = Math.min(50, messages.length);
        byId('alerts').title = text;
    }
    for (const id of ['cameraState','streamStatus','dashboardAccessStatus']) {
        const el = byId(id);
        if (el) new MutationObserver(() => notify(el.textContent)).observe(el, {childList:true,subtree:true});
    }
    function add(tag, text, parent=body) {
        const el = document.createElement(tag);
        el.textContent = t(text);
        parent.append(el);
        return el;
    }
    let generation=0;
    function open(id) {
        body.replaceChildren();
        byId('toolsTitle').textContent = byId(id).textContent;
        if (!dialog.open) dialog.showModal();
        return ++generation;
    }
    byId('dismissTools').onclick = () => dialog.close();
    dialog.onclose = () => { generation++; body.replaceChildren(); };
    const theme = () => document.documentElement.classList.toggle('light',localStorage.theme==='light');
    theme();
    byId('theme').onclick = () => {
        localStorage.theme = localStorage.theme==='light' ? 'dark' : 'light';
        theme();
    };
    byId('expandVideo').onclick = async () => {
        try { await byId('live-view').requestFullscreen(); }
        catch { notify('Full screen unavailable'); }
    };
    byId('alerts').onclick = () => {
        open('alerts');
        if (!messages.length) add('p','No updates yet.');
        const list = add('ol','');
        for (const item of messages) add('li',item.time+' · '+item.text,list);
    };
    async function request(path, options) {
        const response = await fetch(path,options);
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed');
        return data;
    }
    byId('account').hidden = window.TRAFFIC_LOCAL_DEMO_NO_AUTH;
    byId('account').onclick = () => {
        open('account');
        const form = add('form','');
        const name = add('input','',form), password = add('input','',form);
        name.placeholder = t('Username');
        name.autocomplete = 'username';
        password.placeholder = t('Password');
        password.type='password';
        password.autocomplete='current-password';
        name.required=password.required=true;
        const button = add('button','Sign in',form), error = add('p','');
        error.setAttribute('role','alert');
        form.onsubmit = async event => {
            event.preventDefault();
            button.disabled=true;
            try {
                const session = await request('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({name:name.value,password:password.value})});
                byId('dashboardAccessToken').value=session.token;
                await window.setDashboardAccessToken();
                byId('dashboardAccessToken').value='';
                if (!window.TRAFFIC_AUTH_TOKEN) throw new Error('Session unavailable');
                byId('logout').hidden=false;
                dialog.close();
            } catch (e) { error.textContent=e.message; }
            finally { button.disabled=false; password.value=''; }
        };
        name.focus();
    };
    byId('logout').onclick = async () => {
        try { await request('/api/auth/logout',{method:'POST'}); }
        catch { alert('Server logout unavailable. The local session will be cleared.'); }
        finally { location.reload(); }
    };
    function renderTrends(data, cases) {
        add('p',data.date+' · '+data.summary);
        const brief = add('output','');
        const daily = add('button','Daily highlights');
        daily.onclick = async () => {
            daily.disabled=true;
            brief.textContent='Loading…';
            try {
                const report=await request('/api/operations/daily');
                brief.textContent=report.mode+' · '+report.highlights.join(' ');
            } catch(e) { brief.textContent=e.message; }
            finally { daily.disabled=false; }
        };
        const bays=add('p','');
        request('/api/detections').then(d=>{
            bays.textContent=Object.entries(d.parking || {}).map(([name, occupied])=>name+' · '+(occupied?'vehicle observed':'no vehicle observed')).join(' | ');
        }).catch(()=>{bays.textContent='Parking data unavailable';});
        add('h3','Hourly density · last seven days');
        const readout=add('output','Select a time to inspect its samples.');
        for (const [camera,hour,count,n] of data.heat) {
            const button=add('button',camera+' '+hour+':00');
            button.style.backgroundColor='rgba(14,165,150,'+Math.min(.75,.1+count/35)+')';
            button.onclick=()=>{readout.textContent=count+' vehicles per frame · '+n+' samples';};
        }
        for (const [camera,n] of Object.entries(data.forecast))
            add('p',camera+' · estimated next sample: '+n+' vehicles (weighted average)');
        for (const [label,n] of data.categories) add('p',label+' · '+n+' observations');
        for (const [camera,matched,predicted,actual] of data.accuracy)
            add('p',camera+' · '+matched+' matched / '+predicted+' predicted / '+actual+' reviewed labels');
        for (const [camera,coords] of Object.entries(data.locations)) {
            if (!Array.isArray(coords) || coords.length!==2 || !coords.every(Number.isFinite)) continue;
            const link=add('a',camera+' · map ');
            link.href='https://www.openstreetmap.org/?mlat='+coords[0]+'&mlon='+coords[1];
            link.target='_blank'; link.rel='noopener noreferrer';
        }
        for (const [day,state,n] of data.history) add('p',day+' · '+state+' · '+n);
        add('h3','Search recent cases');
        const query=add('input',''), date=add('input',''), list=add('ul','');
        query.placeholder=t('Plate, camera or status');
        date.type='date'; date.setAttribute('aria-label','Case date');
        function filter() {
            list.replaceChildren();
            for (const row of cases) {
                const text=[row.created,row.camera,row.plate,row.violation_type,row.status].join(' · ');
                if (row.created.startsWith(date.value) && text.toLowerCase().includes(query.value.toLowerCase()))
                    add('li',text,list);
            }
            if (!list.children.length) add('li','No matching cases',list);
        }
        query.oninput=date.oninput=filter;
        filter();
    }
    byId('showInsights').onclick=async () => {
        const id=open('showInsights');
        add('p','Loading…');
        try {
            const [data, overview]=await Promise.all([request('/api/operations/trends'),request('/api/operations')]);
            if (id!==generation) return;
            body.replaceChildren();
            renderTrends(data,overview.cases);
        } catch(e) {
            if (id!==generation) return;
            body.replaceChildren();
            add('p',e.message);
            add('button','Retry').onclick=byId('showInsights').onclick;
        }
    };
    byId('voice').onclick=() => {
        open('voice');
        const Speech=window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!Speech) {add('p','Speech recognition unavailable in this browser.'); return;}
        add('p','Say “analytics”, “review” or “notifications”. Your browser may send audio to its speech service.');
        const status=add('p','');
        add('button','Start listening').onclick=()=>{
            const mic=new Speech();
            mic.lang='en-IN';
            mic.onerror=()=>{status.textContent='Microphone unavailable';};
            mic.onresult=e=>{
                const action={analytics:'showInsights',review:'openReview',notifications:'alerts'}[e.results[0][0].transcript.toLowerCase().trim()];
                if (action && byId(action)) {dialog.close(); setTimeout(()=>byId(action).click(),50);}
                else status.textContent='Command not recognized';
            };
            mic.start();
        };
    };
    async function update() {
        byId('logout').hidden=!window.TRAFFIC_AUTH_TOKEN;
        if (document.hidden || !(window.TRAFFIC_AUTH_TOKEN || window.TRAFFIC_LOCAL_DEMO_NO_AUTH)) return;
        try {
            const d=await request('/api/performance');
            byId('resources').textContent='CPU '+d.cpu+'% · '+d.memory_mb+' MB · p95 '+(d.p95_ms??'–')+' ms · '+(d.device||'–');
        } catch { byId('resources').textContent='Metrics unavailable'; }
    }
    setInterval(update,10000);
    update();
})();
