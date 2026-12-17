(() => {
    const panel = document.getElementById('cameraWall');
    const grid = document.getElementById('wallGrid');
    const status = document.getElementById('wallStatus');
    let loading = false;
    const authorized = () => window.TRAFFIC_LOCAL_DEMO_NO_AUTH ||
        (window.TRAFFIC_AUTH_ROLE === 'operator' && window.TRAFFIC_AUTH_TOKEN);
    function text(tag, value) {
        const node = document.createElement(tag);
        node.textContent = value;
        return node;
    }
    function card(camera) {
        const box = document.createElement('article');
        box.append(text('h3', camera.name));
        const age = camera.age === undefined ? '' : ' · ' + camera.age + ' s ago';
        box.append(text('p', camera.status + age));
        if (camera.jpeg) {
            const img = document.createElement('img');
            img.alt = 'Sample from ' + camera.name;
            img.src = 'data:image/jpeg;base64,' + camera.jpeg;
            box.append(img);
            const counts = new Map();
            for (const {label} of camera.objects || []) {
                counts.set(label, (counts.get(label) || 0) + 1);
            }
            if (counts.size) {
                box.append(text('p', Array.from(counts, ([name, count]) => name + ' ? ' + count).join(' ? ')));
            } else if (!camera.findings.length) {
                box.append(text('p', 'No detections in this sample'));
            }
            for (const item of camera.findings) {
                box.append(text('p', item.label + (item.confirmed ? ' · repeated' : ' · provisional') + ' · score ' + Math.round(item.score * 100) + '%'));
            }
        }
        return box;
    }
    async function refresh() {
        if (!panel.open || document.hidden || !authorized()) {
            grid.replaceChildren();
            status.textContent = 'Connect with an operator token to view live samples.';
            return;
        }
        if (loading) return;
        loading = true;
        const token = window.TRAFFIC_AUTH_TOKEN;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 8000);
        try {
            const response = await fetch('/api/operations/cameras', {method:'POST', signal:controller.signal});
            if (!response.ok) throw new Error('Camera service unavailable (HTTP ' + response.status + ')');
            const data = await response.json();
            if (!panel.open || document.hidden || !authorized() || token !== window.TRAFFIC_AUTH_TOKEN) return;
            status.textContent = data.message || 'Monitoring ' + data.cameras.length + ' source(s). Close to pause.';
            grid.replaceChildren(...data.cameras.map(card));
        } catch (error) {
            grid.replaceChildren();
            status.textContent = error.message + ' · Retrying';
        } finally {
            clearTimeout(timeout);
            loading = false;
        }
    }
    document.querySelector('a[href="#cameraWall"]').addEventListener('click', () => { panel.open = true; });
    panel.addEventListener('toggle', refresh);
    document.addEventListener('visibilitychange', refresh);
    setInterval(() => { if (panel.open) refresh(); }, 2000);
})();
