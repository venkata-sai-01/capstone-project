(() => {
    const $ = id => document.getElementById(id);
    const dlg = $('workbench'), body = $('workBody');
    const words = {
        'All objects':['सभी वस्तुएँ','అన్ని వస్తువులు'], 'Vehicles only':['केवल वाहन','వాహనాలు మాత్రమే'],
        'Fast mode':['तेज़ मोड','వేగవంతమైన మోడ్'], 'Detailed mode':['विस्तृत मोड','వివరమైన మోడ్'],
        'Operations':['संचालन','నిర్వహణ'], 'Review cases':['मामले जाँचें','కేసుల సమీక్ష'],
        'Correct detections':['पहचान सुधारें','గుర్తింపులు సవరించండి'],
        'Analytics & reports':['विश्लेषण और रिपोर्ट','విశ్లేషణ, నివేదికలు'],
        'Traffic safety dashboard':['यातायात सुरक्षा डैशबोर्ड','ట్రాఫిక్ భద్రత డాష్‌బోర్డ్'],
        'Live traffic view':['लाइव यातायात','ప్రత్యక్ష ట్రాఫిక్'],
        'Video source':['वीडियो स्रोत','వీడియో మూలం'], 'Camera calibration':['कैमरा सेटिंग','కెమెరా అమరిక'],
        'Frame rate (FPS)':['फ्रेम दर (FPS)','ఫ్రేమ్ రేటు (FPS)'], 'Vehicles Scanned':['वाहन स्कैन किए','స్కాన్ చేసిన వాహనాలు'],
        'Estimated risk':['अनुमानित जोखिम','అంచనా ప్రమాదం'], 'Smart Signal':['स्मार्ट सिग्नल','స్మార్ట్ సిగ్నల్'],
        'Close':['बंद करें','మూసివేయి'], 'Approve':['स्वीकृत करें','ఆమోదించు'], 'Reject':['अस्वीकार करें','తిరస్కరించు'],
        'Replay':['फिर देखें','మళ్లీ చూడండి'], 'Save review':['समीक्षा सहेजें','సమీక్ష దాచు'],
        'Traffic density':['यातायात घनत्व','ట్రాఫిక్ సాంద్రత'], 'Day / night':['दिन / रात','పగలు / రాత్రి'],
        'Model comparison':['मॉडल तुलना','మోడల్ పోలిక'], 'Reports':['रिपोर्ट','నివేదికలు'],
        'Simulation':['सिमुलेशन','అనుకరణ'], 'Disconnected / simulation':['संपर्क टूटा / सिमुलेशन','కనెక్షన్ లేదు / అనుకరణ'],
        'Online':['चालू','ఆన్‌లైన్'], 'Possibly frozen':['चित्र रुका हो सकता है','చిత్రం నిలిచి ఉండవచ్చు'],
        'Possibly blurry':['संभवतः धुंधला','అస్పష్టంగా ఉండవచ్చు'], 'No recent frames':['नया चित्र नहीं','కొత్త ఫ్రేములు లేవు'],
        'Start stream':['स्ट्रीम शुरू करें','స్ట్రీమ్ ప్రారంభించు'], 'Stop stream':['स्ट्रीम रोकें','స్ట్రీమ్ ఆపు'],
        'Use Camera':['कैमरा उपयोग करें','కెమెరా వాడు'], 'Use Simulator':['सिम्युलेटर चलाएँ','సిమ్యులేటర్ వాడు'],
        'Connect':['जोड़ें','కనెక్ట్'], 'Live view':['लाइव दृश्य','ప్రత్యక్ష వీక్షణ'], 'Pilot results':['परीक्षण परिणाम','పరీక్ష ఫలితాలు'],
        'Change video source':['वीडियो स्रोत बदलें','వీడియో మూలాన్ని మార్చు']
    };
    const t = s => words[s]?.[['hi','te'].indexOf($('language').value)] || s;
    function translate() {
        document.querySelectorAll('[data-i],h1,h2,.hud-label,.panel-title,.dashboard-nav a,.stream-footer a,button').forEach(e => {
            const key = e.dataset.i || e.textContent.trim();
            if (!e.childElementCount && words[key]) {
                e.dataset.i = key;
                e.textContent = t(key);
            }
        });
        document.documentElement.lang = $('language').value;
    }
    $('language').onchange = translate;
    new MutationObserver(() => {
        const b = $('streamBtn');
        if (words[b.textContent]) {
            b.dataset.i=b.textContent;
            if (t(b.textContent) !== b.textContent) b.textContent=t(b.textContent);
        }
    }).observe($('streamBtn'), {childList:true});
    async function api(path='', payload, pdf=false) {
        const res = await fetch('/api/operations'+path, payload ? {method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)} : {});
        if (!res.ok) {
            const data = await res.json().catch(()=>({}));
            throw Error(typeof data.detail === 'string' ? data.detail : 'Request failed ('+res.status+')');
        }
        return pdf ? res.blob() : res.json();
    }
    function add(tag, text='', parent=body) {
        const e = document.createElement(tag);
        e.textContent = text;
        parent.append(e);
        return e;
    }
    function row() { const e=add('div'); e.className='oprow'; return e; }
    function bind(el, fn) {
        el.onclick = async () => {
            $('notice').textContent='';
            el.disabled=true;
            try { await fn(); } catch(e) { $('notice').textContent=e.message; }
            finally { el.disabled=false; }
        };
        return el;
    }
    function button(parent,label,fn) { return bind(add('button',t(label),parent),fn); }
    const select = (parent,items) => {
        const s=add('select','',parent);
        items.forEach(i=>s.add(new Option(i,i)));
        return s;
    };
    let timer;
    function open(title) {
        clearTimeout(timer);
        body.replaceChildren();
        $('workTitle').textContent=t(title);
        if (!dlg.open) dlg.showModal();
    }
    $('closeWork').onclick=()=>dlg.close();
    dlg.onclose=()=>{ clearTimeout(timer); body.replaceChildren(); };
    async function refresh() {
        const info=await api();
        $('cameraState').textContent=t(info.health)+' · '+info.device;
        showMode(info.all_objects);
        $('fastMode').setAttribute('aria-pressed', String(info.fast));
        $('fastMode').textContent=t('Fast mode')+(info.fast?' ✓':'');
        $('pending').textContent=info.cases.filter(c=>c.status==='Pending').length;
        $('completion').hidden=!info.progress;
        $('completion').value=info.progress?.percent || 0;
        $('eta').textContent=info.progress ? info.progress.percent+'% · ETA '+(info.progress.eta ?? '…')+' s' : '';
        return info;
    }
    setInterval(()=>{
        if (window.TRAFFIC_AUTH_TOKEN || window.TRAFFIC_LOCAL_DEMO_NO_AUTH)
            refresh().catch(()=>{$('cameraState').textContent='Unavailable';});
    },4000);
    async function reviews() {
        open('Review cases');
        const {cases}=await refresh();
        add('p','Simulated plates. Check the highlighted vehicle and evidence before deciding.');
        if (!cases.length) add('p','No cases recorded.');
        for (const c of cases) {
            const line=row();
            button(line,c.status,async()=>{
                open('Review cases');
                const e=await api('/evidence/'+c.id,{});
                button(row(),'All cases',reviews);
                add('p',[c.created,c.camera,c.plate,c.v_type,c.violation_type,Math.round(c.speed)+' km/h · limit '+c.limit].join(' · '));
                const img=add('img');
                const url=data=>'data:image/jpeg;base64,'+data;
                img.src=url(e.photo);
                img.alt='Recorded traffic evidence';
                const line=row();
                button(line,'Replay',()=>{
                    clearTimeout(timer);
                    function show(i) {
                        if (i===e.frames.length) { img.src=url(e.photo); return; }
                        img.src=url(e.frames[i][1]);
                        timer=setTimeout(()=>show(i+1),i+1<e.frames.length ? 1000*(e.frames[i+1][0]-e.frames[i][0]) : 220);
                    }
                    show(0);
                });
                add('span',e.recording?'Still recording. Reopen for the latest frames.':
                    (e.frames.length ? e.frames[0][0]+' to +'+e.frames.at(-1)[0]+' s' : 'No replay'),line);
                if (e.status!=='Pending') { add('p',[e.status,c.note,c.challan].filter(Boolean).join(' · ')); return; }
                const controls=row(), reason=add('input','',controls);
                reason.placeholder='Reason for decision';
                reason.maxLength=500;
                for (const action of ['Approve','Reject']) button(controls,action,async()=>{
                    if (!reason.value.trim()) throw Error('Enter a reason first.');
                    if (!confirm(t(action)+' · '+c.plate+' · '+c.violation_type+'?')) return;
                    await api('/decision/'+c.id,{action:action.toLowerCase(),reason:reason.value});
                    await reviews();
                });
            });
            add('span',[c.created,c.camera,c.plate,c.violation_type].join(' · '),line);
        }
    }
    function showMode(enabled) {
        const button=$('objectMode');
        button.setAttribute('aria-pressed',String(enabled));
        button.setAttribute('aria-label',t(enabled?'All objects':'Vehicles only'));
        button.dataset.i=enabled?'All objects':'Vehicles only';
        button.textContent=t(button.dataset.i);
    }
    bind($('objectMode'),async()=>{
        const enabled=$('objectMode').getAttribute('aria-pressed')!=='true';
        try {
            const response=await api('/objects?enabled='+enabled,{});
            showMode(response.all_objects);
        } catch(e) { $('cameraState').textContent=e.message; }
    });
    bind($('fastMode'),async()=>{
        const fast=$('fastMode').getAttribute('aria-pressed')!=='true';
        try {
            await api('/performance?fast='+fast,{});
            await refresh();
        } catch(e) { $('cameraState').textContent=e.message; }
    });
    bind($('openReview'),reviews);
    bind($('openCorrection'),async()=>{
        open('Correct detections');
        const data=await api('/capture',{}), img=new Image();
        img.src='data:image/jpeg;base64,'+data.image;
        await img.decode();
        add('p','Select a vehicle to change its label or redraw its box. Choose Add for a missed vehicle. Check every vehicle before saving.');
        const canvas=add('canvas'), ctx=canvas.getContext('2d');
        canvas.width=img.width; canvas.height=img.height;
        const boxes=data.detections.filter(d=>d.kind==='vehicle').map(d=>({
            bbox:d.bbox.map(Math.round),label:data.classes.includes(d.label)?d.label:({bike:'motorcycle',lorry:'truck'}[d.label]||'vehicle fallback')
        }));
        const controls=row(), pick=select(controls,[]), label=select(controls,data.classes);
        let active=-1,start;
        function draw() {
            ctx.drawImage(img,0,0);
            boxes.forEach(({bbox:[x,y,r,b],label},i)=>{
                ctx.lineWidth=4; ctx.strokeStyle=i===active?'#ffd166':'#38e8d6';
                ctx.strokeRect(x,y,r-x,b-y); ctx.fillStyle=ctx.strokeStyle; ctx.font='bold 22px sans-serif';
                ctx.fillText((i+1)+' '+label,x,Math.max(23,y-5));
            });
        }
        function update(i) {
            active=i; pick.replaceChildren(new Option('+ Add','-1'));
            boxes.forEach((b,j)=>pick.add(new Option((j+1)+' '+b.label,j)));
            pick.value=String(i);
            if(i>=0) label.value=boxes[i].label;
            draw();
        }
        pick.onchange=()=>update(+pick.value);
        label.onchange=()=>{if(active>=0){ boxes[active].label=label.value; update(active); }};
        button(controls,'Remove',()=>{if(active>=0) boxes.splice(active,1); update(-1);});
        const point=e=>[Math.round(e.offsetX*img.width/canvas.clientWidth),Math.round(e.offsetY*img.height/canvas.clientHeight)]
            .map((v,i)=>Math.max(0,Math.min(v,i?img.height:img.width)));
        canvas.onpointerdown=e=>{start=point(e); canvas.setPointerCapture(e.pointerId);};
        canvas.onpointermove=e=>{
            if (!start) return;
            const [x,y]=point(e); draw(); ctx.strokeStyle='#ffd166';ctx.strokeRect(...start,x-start[0],y-start[1]);
        };
        canvas.onpointercancel=()=>{start=null;draw();};
        canvas.onpointerup=e=>{
            if(!start) return;
            const [a,b]=start,[x,y]=point(e); start=null;
            if(Math.abs(a-x)<4||Math.abs(b-y)<4) return draw();
            const i=active<0?boxes.length:active;
            boxes[i]={label:label.value,bbox:[Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)]};
            update(i);
        };
        update(-1);
        const save=row(), lighting=select(save,['day','night']);
        button(save,'Save review',async()=>{
            if (!confirm('Save all '+boxes.length+' vehicle annotations for training?')) return;
            await api('/corrections',{capture:data.capture,boxes,lighting:lighting.value});
            body.replaceChildren();add('p','Saved reviewed frame and YOLO labels locally.');
        }).className='save';
    });
    bind($('openAnalytics'),async()=>{
        open('Analytics & reports');
        const info=await refresh();
        add('h3',t('Traffic density'));
        add('p','Last 24 hours · mean vehicles per sampled frame by source. Warmer means busier.');
        for(const [name,avg,peak,n] of info.density){
            const tile=add('div',name+' · '+avg+' average · '+peak+' peak · '+n+' samples');
            tile.className='heat'; tile.style.backgroundColor='hsl('+ (190-178*avg/Math.max(1,info.density[0][1]))+' 65% 28%)';
        }
        add('h3',t('Day / night'));
        for(const key of ['day','night']){
            const g=info.lighting[key];
            const review=info.reviewed[key];
            if (review) {
                const [hits,predictions,actual]=review;
                add('p',key+' · '+hits+' matched of '+actual+' reviewed vehicles · '+(predictions-hits)+' false alarms (IoU ≥ 0.50)');
            }
            if(g || !review) add('p',key+' · '+(g ? g.correct+' / '+g.total+' correct labels ('+Math.round(100*g.correct/g.total)+'%)' : 'No reviewed labels'));
        }
        add('h3',t('Reports'));
        const controls=row(), date=add('input','',controls);
        date.type='date'; date.valueAsNumber=Date.now()-new Date().getTimezoneOffset()*60000;
        for(const [title,length] of [['Daily PDF',10],['Monthly PDF',7]]) button(controls,title,async()=>{
            const period=date.value.slice(0,length);
            const blob=await api('/reports/'+period,null,true);
            const a=document.createElement('a');
            a.href=URL.createObjectURL(blob); a.download='traffic-'+period+'.pdf'; a.click();
            setTimeout(()=>URL.revokeObjectURL(a.href),5000);
        });
        add('h3',t('Model comparison'));
        const report=await api('/models');
        add('p',report.frames+' IDD frames · 40% confidence · IoU ≥ 0.50. Frame accuracy counts frames with no misses or false positives for that class, including empty frames. FPS measures CPU prediction only.');
        const table=add('table'), header=add('tr','',table);
        ['Model','Vehicle','Frame accuracy','Precision','Recall','FPS'].forEach(v=>add('th',v,header));
        const pct=(a,b)=>b?(100*a/b).toFixed(1)+'%':'—';
        report.models.forEach((m,i)=>Object.entries(m.classes).forEach(([name,c])=>{
            const tr=add('tr','',table);
            [m.model,name,pct(c.exact,report.frames),pct(c.found,c.predicted),pct(c.found,c.labeled),m.fps].forEach(v=>add('td',v,tr));
        }));
    });
})();
