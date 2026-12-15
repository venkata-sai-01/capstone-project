(() => {
    const $ = id => document.getElementById(id);
    const dlg = $('workbench'), body = $('workBody');
    const words = {
        'Toggle theme':['थीम बदलें','థీమ్ మార్చండి'], 'Full screen':['पूर्ण स्क्रीन','పూర్తి స్క్రీన్'],
        'Traffic insights':['यातायात विश्लेषण','ట్రాఫిక్ విశ్లేషణ'], 'Voice commands':['आवाज़ से निर्देश','వాయిస్ ఆదేశాలు'],
        'Notifications':['सूचनाएँ','నోటిఫికేషన్లు'], 'Sign in':['साइन इन','సైన్ ఇన్'], 'Sign out':['साइन आउट','సైన్ అవుట్'],
        'Junction cameras & plate recognition':['जंक्शन कैमरे और नंबर प्लेट पहचान','జంక్షన్ కెమెరాలు మరియు నంబర్ ప్లేట్ గుర్తింపు'],
        'Vehicle detection pilot results':['वाहन पहचान परीक्षण परिणाम','వాహన గుర్తింపు పరీక్ష ఫలితాలు'],
        'System status':['सिस्टम स्थिति','సిస్టమ్ స్థితి'], 'Submit Report':['रिपोर्ट भेजें','నివేదిక పంపండి'],
        'Search':['खोजें','వెతకండి'], 'Cancel':['रद्द करें','రద్దు'], 'Export CSV':['CSV डाउनलोड','CSV ఎగుమతి'],
        'Force Red':['लाल करें','ఎరుపు'], 'Force Yellow':['पीला करें','పసుపు'], 'Force Green':['हरा करें','ఆకుపచ్చ'],
        'Auto':['स्वचालित','స్వయంచాలకం'], 'Simulate green corridor':['ग्रीन कॉरिडोर डेमो','గ్రీన్ కారిడార్ డెమో'],
        'Record local SOS demo':['स्थानीय SOS डेमो दर्ज करें','స్థానిక SOS డెమో నమోదు'],
        'Ask about this result':['परिणाम के बारे में पूछें','ఫలితం గురించి అడగండి'],
        'Location':['स्थान','స్థానం'], 'Local hash-linked records':['स्थानीय रिकॉर्ड','స్థానిక రికార్డులు'],
        'API token':['API टोकन','API టోకెన్'], 'Search the local demo registry':['स्थानीय रजिस्ट्री खोजें','స్థానిక రిజిస్ట్రీలో వెతకండి'],
        'Local Citizen Safety Demo Records':['नागरिक सुरक्षा डेमो','పౌర భద్రత డెమో'],
        'Local Simulated Adaptive Signal':['सिग्नल डेमो','సిగ్నల్ డెమో'],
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
    Object.assign(words, {
  "Skip to dashboard controls": [
    "डैशबोर्ड नियंत्रण पर जाएँ",
    "డాష్‌బోర్డ్ నియంత్రణలకు వెళ్లండి"
  ],
  "Local prototype with simulated enforcement and signals.": [
    "स्थानीय डेमो में चालान और सिग्नल काल्पनिक हैं।",
    "స్థానిక డెమోలో చలాన్లు, సిగ్నళ్లు అనుకరణలు."
  ],
  "Stream is off": [
    "वीडियो बंद है",
    "వీడియో ఆఫ్‌లో ఉంది"
  ],
  "Stream stopped. Start it again when ready.": [
    "वीडियो बंद है। फिर से शुरू करें।",
    "వీడియో ఆగింది. మళ్లీ ప్రారంభించండి."
  ],
  "Start the stream to see the current video source.": [
    "वीडियो स्रोत देखने के लिए स्ट्रीम शुरू करें।",
    "వీడియో మూలం చూడటానికి స్ట్రీమ్ ప్రారంభించండి."
  ],
  "Junction cameras": [
    "चौराहे के कैमरे",
    "జంక్షన్ కెమెరాలు"
  ],
  "Citizen demo": [
    "नागरिक डेमो",
    "పౌర డెమో"
  ],
  "Calibration": [
    "अंशांकन",
    "కాలిబ్రేషన్"
  ],
  "Records": [
    "रिकॉर्ड",
    "రికార్డులు"
  ],
  "AI Stack": [
    "एआई तकनीक",
    "ఏఐ సాంకేతికత"
  ],
  "Local prototype": [
    "स्थानीय प्रोटोटाइप",
    "స్థానిక నమూనా"
  ],
  "Signal Control": [
    "सिग्नल नियंत्रण",
    "సిగ్నల్ నియంత్రణ"
  ],
  "Waiting for data": [
    "डेटा की प्रतीक्षा",
    "డేటా కోసం వేచి ఉంది"
  ],
  "Local simulation only": [
    "केवल स्थानीय डेमो",
    "స్థానిక అనుకరణ మాత్రమే"
  ],
  "Records Storage": [
    "रिकॉर्ड संग्रह",
    "రికార్డుల నిల్వ"
  ],
  "Local Object Detection Demo": [
    "वस्तु पहचान डेमो",
    "వస్తు గుర్తింపు డెమో"
  ],
  "Supported categories": [
    "उपलब्ध श्रेणियाँ",
    "అందుబాటులో ఉన్న వర్గాలు"
  ],
  "Waiting for model": [
    "मॉडल की प्रतीक्षा",
    "మోడల్ కోసం వేచి ఉంది"
  ],
  "Connect to view camera health": [
    "कैमरे की स्थिति देखने के लिए जुड़ें",
    "కెమెరా స్థితిని చూడటానికి కనెక్ట్ అవ్వండి"
  ],
  "Choose a video file (MP4, AVI, MOV, or MKV)": [
    "वीडियो चुनें (MP4, AVI, MOV, MKV)",
    "వీడియో ఎంచుకోండి (MP4, AVI, MOV, MKV)"
  ],
  "Hazard or reckless-driving description": [
    "खतरे या लापरवाह ड्राइविंग का विवरण",
    "ప్రమాదం లేదా నిర్లక్ష్య డ్రైవింగ్ వివరాలు"
  ],
  "Local Demo Registry Query & HSRP Format Check": [
    "डेमो रजिस्ट्री और HSRP जाँच",
    "డెమో రిజిస్ట్రీ మరియు HSRP తనిఖీ"
  ],
  "I measured the road distance between the lines": [
    "मैंने रेखाओं के बीच की दूरी मापी है",
    "రేఖల మధ్య రహదారి దూరాన్ని కొలిచాను"
  ],
  "Permitted travel across both lines": [
    "दोनों रेखाओं पर अनुमत दिशा",
    "రెండు రేఖలపై అనుమతించిన దిశ"
  ],
  "Both directions / unknown": [
    "दोनों दिशाएँ / अज्ञात",
    "రెండు దిశలు / తెలియదు"
  ],
  "Line 1 to line 2": [
    "रेखा 1 से 2",
    "రేఖ 1 నుండి 2 వరకు"
  ],
  "Line 2 to line 1": [
    "रेखा 2 से 1",
    "రేఖ 2 నుండి 1 వరకు"
  ],
  "Left side up, right side down": [
    "बाएँ ऊपर, दाएँ नीचे",
    "ఎడమ పైకి, కుడి కిందకు"
  ],
  "Left side down, right side up": [
    "बाएँ नीचे, दाएँ ऊपर",
    "ఎడమ కిందకు, కుడి పైకి"
  ],
  "Road divider in split-direction view (x pixels)": [
    "सड़क विभाजक (x पिक्सेल)",
    "రోడ్డు డివైడర్ (x పిక్సెల్స్)"
  ],
  "Driver position in a front-facing view": [
    "सामने से चालक की स्थिति",
    "ముందు నుంచి డ్రైవర్ స్థానం"
  ],
  "Unknown / mixed views": [
    "अज्ञात / मिश्रित दृश्य",
    "తెలియదు / మిశ్రమ దృశ్యాలు"
  ],
  "Image left": [
    "चित्र में बाएँ",
    "చిత్రంలో ఎడమ"
  ],
  "Image right": [
    "चित्र में दाएँ",
    "చిత్రంలో కుడి"
  ],
  "Detection Confidence Threshold": [
    "पहचान की न्यूनतम विश्वसनीयता",
    "గుర్తింపు కనీస విశ్వాసం"
  ],
  "Speed Limit": [
    "गति सीमा",
    "వేగ పరిమితి"
  ],
  "Calibration Distance": [
    "अंशांकन दूरी",
    "కాలిబ్రేషన్ దూరం"
  ],
  "Trap Line 1 (Y)": [
    "पहली रेखा (Y)",
    "మొదటి రేఖ (Y)"
  ],
  "Trap Line 2 (Y)": [
    "दूसरी रेखा (Y)",
    "రెండవ రేఖ (Y)"
  ],
  "Daily highlights": [
    "दैनिक सारांश",
    "రోజువారీ సారాంశం"
  ],
  "Search recent cases": [
    "हाल के मामले खोजें",
    "ఇటీవలి కేసులను వెతకండి"
  ],
  "No matching cases": [
    "कोई मिलान नहीं",
    "సరిపోలే కేసులు లేవు"
  ],
  "No updates yet.": [
    "अभी कोई सूचना नहीं।",
    "ఇంకా సమాచారం లేదు."
  ],
  "Retry": [
    "फिर प्रयास करें",
    "మళ్లీ ప్రయత్నించండి"
  ],
  "Hourly density · last seven days": [
    "प्रति घंटा घनत्व · पिछले सात दिन",
    "గంటల వారీ సాంద్రత · గత ఏడు రోజులు"
  ],
  "Username": [
    "उपयोगकर्ता नाम",
    "వినియోగదారు పేరు"
  ],
  "Password": [
    "पासवर्ड",
    "సంకేతపదం"
  ],
  "Start listening": [
    "सुनना शुरू करें",
    "వినడం ప్రారంభించండి"
  ],
  "Plate, camera or status": [
    "नंबर, कैमरा या स्थिति",
    "ప్లేట్, కెమెరా లేదా స్థితి"
  ],
  "Loading…": [
    "लोड हो रहा है…",
    "లోడ్ అవుతోంది…"
  ]
});
    const t = s => words[s]?.[['hi','te'].indexOf($('language').value)] || s;
    window.trafficText = t;
    const originals = new WeakMap();
    function translate() {
        document.querySelectorAll('label,option,span,p,.overview-title,.hud-val,.skip-link').forEach(el => {
            for (const node of el.childNodes) {
                if (node.nodeType !== Node.TEXT_NODE) continue;
                const value = node.nodeValue.trim();
                const key = originals.get(node) || value;
                if (words[key]) {
                    originals.set(node,key);
                    node.nodeValue=node.nodeValue.replace(value,t(key));
                }
            }
        });
        document.querySelectorAll('[data-i],h1,h2,summary,label,.hud-label,.panel-title,.dashboard-nav a,.stream-footer a,button').forEach(e => {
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
        const save=row(), lighting=select(save,['day','night','rain']);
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
        for(const key of ['day','night','rain']){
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
