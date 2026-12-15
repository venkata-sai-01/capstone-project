const pilotPanel = document.getElementById('pilot-results');
const pilotButton = document.getElementById('pilotAsk');
let pilotFrameId;

document.querySelector('a[href="#pilot-results"]').addEventListener('click', () => {
    pilotPanel.open = true;
});
pilotPanel.addEventListener('toggle', async () => {
    if (!pilotPanel.open || pilotFrameId) return;
    const summary = document.getElementById('pilotSummary');
    try {
        const response = await fetch(new URL('/pilot/source/metrics', location.origin).href);
        if (!response.ok) throw new Error('Pilot results could not be loaded.');
        const report = await response.json();
        const example = report.fine_tuned_miss;
        const row = report.fine_tuned.classes[example.class];
        summary.textContent = `Across ${report.frames.length} test frames, the fine-tuned model detected ${row.matched} of ${row.labeled} labeled ${example.class}s at confidence ${report.confidence}. The yellow box shows the dataset annotation.`;
        pilotFrameId = example.frame;
        pilotButton.disabled = false;
    } catch {
        summary.textContent = 'Pilot results are unavailable. Reopen this section to retry.';
    }
});
document.getElementById('pilotForm').addEventListener('submit', async event => {
    event.preventDefault();
    const question = document.getElementById('pilotQuestion').value.trim();
    const output = document.getElementById('pilotAnswer');
    if (!question || !pilotFrameId || pilotButton.disabled) return;
    pilotButton.disabled = true;
    output.textContent = 'Checking the pilot evidence…';
    try {
        const response = await fetch('/api/pilot/ask', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({example_id: pilotFrameId, question})
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || 'Unable to retrieve an answer.');
        const answer = document.createElement('p');
        answer.textContent = result.answer;
        const mode = document.createElement('small');
        mode.textContent = result.mode;
        const list = document.createElement('ul');
        for (const source of result.sources) {
            const item = document.createElement('li');
            const link = document.createElement('a');
            link.href = source.url;
            link.textContent = source.text;
            link.target = '_blank';
            link.rel = 'noopener';
            item.append(link);
            list.append(item);
        }
        output.replaceChildren(answer, mode, list);
    } catch (error) {
        output.textContent = error.message;
    } finally {
        pilotButton.disabled = false;
    }
});

let pc = null;
        let ws = null;  
        let dataChannel = null;  

        async function refreshDatabaseStatus() {
            const badge = document.getElementById('databaseStatusBadge');
            try {
                const response = await fetch('/api/health');
                if (!response.ok) throw new Error(`Database health returned HTTP ${response.status}`);
                const health = await response.json();
                badge.innerText = `DATABASE: ${health.database.toUpperCase()} ONLINE`;
                badge.style.color = 'var(--accent-green)';
            } catch (error) {
                badge.innerText = 'DATABASE: UNAVAILABLE';
                badge.style.color = 'var(--accent-red)';
                console.error('Database health check failed', error);
            }
        }

        async function refreshSystemOverview() {
            try {
                const response = await fetch('/api/system/overview');
                if (!response.ok) throw new Error('Overview request failed');
                const overview = await response.json();
                const sourceMode = overview.system_summary?.video_source || 'unknown';
                document.getElementById('videoSourceStatus').textContent =
                    `Video source: ${{
                        camera: 'camera',
                        simulator: 'built-in simulator (demo)',
                        uploaded_video: 'uploaded video',
                        unknown: 'unknown'
                    }[sourceMode] || sourceMode}`;
                document.getElementById('overviewAiStack').innerText = 'YOLO / Edge Vision';
                document.getElementById('overviewAiStatus').innerText =
                    overview.deployment_class === 'local_prototype' ? 'Prototype running' : 'Operational';
                document.getElementById('overviewSignalMode').innerText = overview.system_summary?.adaptive_signal ? 'Adaptive' : 'Manual';
                document.getElementById('overviewSignalStatus').innerText = 'Local simulation only';
                document.getElementById('overviewDispatchMode').innerText = overview.database ? overview.database.toUpperCase() : 'DATABASE';
                document.getElementById('overviewDispatchStatus').innerText = 'Local records; no external dispatch';
            } catch (error) {
                console.error('System overview refresh failed', error);
            }
        }
        refreshDatabaseStatus();
        refreshSystemOverview();
        window.setInterval(refreshDatabaseStatus, 30000);
        window.setInterval(refreshSystemOverview, 15000);
        document.addEventListener('DOMContentLoaded', () => {
            const apiExplorerLink = document.getElementById('apiExplorerLink');
            if (apiExplorerLink && window.TRAFFIC_API_INTERFACE_URL) {
                apiExplorerLink.href = window.TRAFFIC_API_INTERFACE_URL;
                apiExplorerLink.target = '_blank';
                apiExplorerLink.rel = 'noopener noreferrer';
            }
        });

        function renderDetections(data) {
            const summary = document.getElementById('detectionSummary');
            const list = document.getElementById('detectionList');
            const detections = Array.isArray(data.detections) ? data.detections : [];
            const counts = data.object_counts && typeof data.object_counts === 'object' ? data.object_counts : {};
            document.getElementById('detectionModelLabel').textContent =
                `Model: ${[data.detection_model, data.auxiliary_model, data.scene_model].filter(Boolean).join(' + ') || 'unknown'} · ${detections.length} visible`;

            const categories = data.supported_labels || [];
            const catalog = document.getElementById('categoryNames');
            const labels = categories.join(' · ');
            if (catalog.textContent !== labels) catalog.textContent = labels;
            document.getElementById('categoryCount').textContent =
                categories.length + ' categories · ' + (data.all_objects ? 'All objects' : 'Vehicles only');
            summary.replaceChildren();
            const countEntries = Object.entries(counts);
            if (!countEntries.length) {
                const emptySummary = document.createElement('span');
                emptySummary.className = 'overview-delta';
                emptySummary.textContent = 'No objects detected in the latest frame.';
                summary.appendChild(emptySummary);
            } else {
                countEntries.forEach(([label, count]) => {
                    const chip = document.createElement('span');
                    chip.className = 'detection-chip';
                    chip.textContent = `${label} × ${count}`;
                    summary.appendChild(chip);
                });
            }

            list.replaceChildren();
            if (!detections.length) {
                const emptyList = document.createElement('div');
                emptyList.className = 'overview-delta';
                emptyList.textContent = 'No detections received in the latest frame.';
                list.appendChild(emptyList);
                return;
            }

            detections.forEach((detection) => {
                const item = document.createElement('div');
                item.className = 'detection-item';
                const identity = document.createElement('span');
                identity.textContent = `${detection.label || 'Unknown'} · #${detection.track_id ?? '?'}`;
                const score = document.createElement('small');
                const confidence = Number(detection.confidence);
                score.textContent = Number.isFinite(confidence) ? `${Math.round(confidence * 100)}%` : 'N/A';
                if (detection.kind === 'advisory') identity.textContent += ' · Advisory';
                if (detection.kind === 'vehicle') {
                    const details = [];
                    if (Number.isFinite(detection.speed_kmh)) details.push(detection.speed_kmh + ' km/h');
                    if (detection.overspeed) details.push('Over speed limit');
                    if (detection.wrong_way) details.push('Wrong way');
                    if (detection.driver_seatbelt && detection.driver_seatbelt !== 'not applicable') {
                        details.push('Belt: ' + detection.driver_seatbelt);
                    }
                    if (details.length) identity.textContent += ' | ' + details.join(' | ');
                }
                item.append(identity, score);
                list.appendChild(item);
            });
        }

        function escapeHtml(value) {
            return String(value ?? '').replace(/[&<>"']/g, character => ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                '"': '&quot;',
                "'": '&#39;'
            })[character]);
        }

        function safeSnapshotUrl(value) {
            try {
                const url = new URL(value, window.TRAFFIC_API_BASE);
                if (url.origin !== new URL(window.TRAFFIC_API_BASE).origin ||
                    url.pathname !== '/api/view_snapshot') return '#';
                return url.href;
            } catch {
                return '#';
            }
        }

        function applyTelemetry(data) {  
            if (!data) return;  
            document.getElementById('valFps').innerText = Number.isFinite(data.fps) ? data.fps.toFixed(1) : 'Waiting for data';  
            document.getElementById('valPassed').innerText = data.total_passed ?? 'Waiting for data';  
            document.getElementById('valViolations').innerText = data.total_violations ?? 'Waiting for data';  
            renderDetections(data);

            const risk = data.predictive_risk_score;
            const hasRisk = Number.isFinite(risk);
            const riskValue = hasRisk ? risk.toFixed(0) + '%' : 'Waiting for data';
            const level = risk > 70 ? 'HIGH' : risk > 40 ? 'ELEVATED' : 'NORMAL';
            const color = !hasRisk ? 'var(--text-muted)' : risk > 70 ? 'var(--accent-red)' :
                risk > 40 ? 'var(--accent-gold)' : 'var(--accent-green)';
            document.getElementById('overviewRiskLevel').textContent = riskValue;
            const riskCard = document.getElementById('valRisk');
            riskCard.textContent = riskValue;
            riskCard.style.color = color;
            const riskLabel = document.getElementById('riskScoreLabel');
            riskLabel.textContent = hasRisk ? riskValue + ' (' + level + ')' : riskValue;
            riskLabel.style.color = color;
            document.getElementById('riskFillBar').style.width = (hasRisk ? Math.min(100, Math.max(0, risk)) : 0) + '%';

            if (data.traffic_signal) {  
                const sigVal = document.getElementById('valSignal');  
                if (data.green_corridor && data.green_corridor.active) {  
                    sigVal.innerText = "EMERGENCY GREEN";  
                    sigVal.style.color = "#10b981";  
                    document.getElementById('adaptiveModeText').innerText = "GREEN CORRIDOR ACTIVE";  
                } else {  
                    sigVal.innerText = data.traffic_signal.phase;  
                    sigVal.style.color = data.traffic_signal.phase === "GREEN" ? "var(--accent-green)" : (data.traffic_signal.phase === "YELLOW" ? "var(--accent-gold)" : "var(--accent-red)");  
                    document.getElementById('adaptiveModeText').innerText = data.traffic_signal.adaptive_active ? "ENABLED" : "MANUAL OVERRIDE";  
                }  
            }  

            if (data.weather) {  
                document.getElementById('weatherText').innerText = `${data.weather.visibility_pct}% (${data.weather.weather_condition || data.weather.condition})`;  
                document.getElementById('advisoryLimitText').innerText = `${data.weather.advisory_speed_kmh} km/h`;  
            }  

            if (data.carbon_emissions) {  
                document.getElementById('co2Text').innerText = `${data.carbon_emissions.total_co2_kg} kg`;  
            }  

            if (data.blockchain) {  
                document.getElementById('blockchainStatusBadge').innerText = `LOCAL HASH-LINKED LEDGER: ${data.blockchain.verified ? 'INTEGRITY OK' : 'INTEGRITY FAILURE'} (${data.blockchain.total_blocks} RECORDS)`;
            }  

            if (data.rto_gateway_status) {  
                document.getElementById('rtoStatusText').innerText = "Gateway: " + data.rto_gateway_status;  
            }  

            if (data.recent_violations && data.recent_violations.length > 0) {  
                const logBox = document.getElementById('violationLogBox');  
                logBox.innerHTML = data.recent_violations.map(v =>   
                    `<a href="${escapeHtml(safeSnapshotUrl(v.snapshot_url))}" target="_blank" rel="noopener noreferrer" class="violation-item" style="${v.cctns_alert ? 'border-left-color: #f59e0b; background: rgba(245,158,11,0.1);' : ''}">
                        <div>  
                            <strong>[${escapeHtml(v.challan_no)}] ${escapeHtml(v.plate)}</strong> ${v.cctns_alert ? '<span style="color: #f59e0b;">⚠️ HOTLIST</span>' : ''}<br>
                            <span style="color: var(--text-muted)">${escapeHtml(v.owner)} | Block #${escapeHtml(v.blockchain_block)} | ${escapeHtml(v.violation)}</span>
                        </div>  
                        <div style="text-align: right;">  
                            <div class="speed-tag">${escapeHtml(v.speed)} km/h</div>
                            <div class="fine-tag">Rs. ${escapeHtml(v.fine)}</div>
                        </div>  
                    </a>`  
                ).join('');  
            }  

        }  

        document.getElementById('violationLogBox').addEventListener('click', async event => {
            const link = event.target.closest('a.violation-item');
            if (!link || link.href.endsWith('#')) return;
            event.preventDefault();
            const preview = window.open('about:blank', '_blank');
            if (!preview) {
                alert('Allow pop-ups to open protected evidence.');
                return;
            }
            try {
                const response = await fetch(link.href);
                if (!response.ok) throw new Error('Evidence access failed. Check your viewer token.');
                const objectUrl = URL.createObjectURL(await response.blob());
                preview.location.href = objectUrl;
                window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
            } catch (error) {
                preview.close();
                alert(error.message);
            }
        });

        let telemetryFramePending = false;
        let latestTelemetry = null;
        function queueTelemetry(data) {
            latestTelemetry = data;
            if (telemetryFramePending) return;
            telemetryFramePending = true;
            requestAnimationFrame(() => {
                telemetryFramePending = false;
                const current = latestTelemetry;
                latestTelemetry = null;
                if (current) applyTelemetry(current);
            });
        }

        function initWebSocket() {  
            if (!window.TRAFFIC_AUTH_TOKEN && !window.TRAFFIC_LOCAL_DEMO_NO_AUTH) return;
            try {  
                const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';  
                ws = new WebSocket(protocol + '//' + window.location.host + '/ws/telemetry');  
                window.dashboardTelemetrySocket = ws;
                ws.onopen = () => {
                    if (!window.TRAFFIC_LOCAL_DEMO_NO_AUTH) {
                        ws.send(JSON.stringify({
                            type: 'auth',
                            token: window.TRAFFIC_AUTH_TOKEN || ''
                        }));
                    }
                };
                ws.onmessage = (event) => {  
                    try {
                        const message = JSON.parse(event.data);
                        if (!message.error) queueTelemetry(message);
                    } catch (error) {
                        console.error('Invalid telemetry message', error);
                    }
                };  
                ws.onclose = () => {
                    if (window.TRAFFIC_AUTH_TOKEN || window.TRAFFIC_LOCAL_DEMO_NO_AUTH) setTimeout(initWebSocket, 4000);
                };
                ws.onerror = () => { ws.close(); };  
            } catch (error) {
                console.error('WebSocket initialization failed', error);
                window.setTimeout(initWebSocket, 4000);
            }
        }  
        window.startDashboardTelemetry = initWebSocket;
        if (window.TRAFFIC_AUTH_TOKEN || window.TRAFFIC_LOCAL_DEMO_NO_AUTH) initWebSocket();

        const streamVideo = document.getElementById('streamVideo');
        const streamButton = document.getElementById('streamBtn');
        const streamPlaceholder = document.getElementById('streamPlaceholder');
        const streamStatus = document.getElementById('streamStatus');

        function showStreamState(placeholder, message) {
            streamPlaceholder.textContent = placeholder;
            streamPlaceholder.hidden = !placeholder;
            streamStatus.textContent = message;
        }

        let retryTimer, retryCount = 0;
        function retryStream() {
            if (!window.TRAFFIC_AUTH_TOKEN && !window.TRAFFIC_LOCAL_DEMO_NO_AUTH) return;
            if (retryCount >= 4) return;
            const delay = 1000 * 2 ** retryCount++;
            streamStatus.textContent = 'Reconnecting in ' + delay / 1000 + 's…';
            retryTimer = setTimeout(() => { if (!pc) toggleStream(); }, delay);
        }

        function endStream(placeholder, message) {
            const connection = pc;
            pc = null;
            if (connection) connection.close();
            dataChannel = null;
            streamVideo.srcObject = null;
            streamButton.disabled = false;
            streamButton.textContent = 'Start stream';
            showStreamState(placeholder, message);
        }

        streamVideo.addEventListener('playing', () => {
            retryCount = 0;
            if (pc && streamVideo.srcObject) showStreamState('', 'Stream is live.');
        });

        async function toggleStream() {
            clearTimeout(retryTimer);
            if (pc) {
                endStream('Stream is off', 'Stream stopped. Start it again when ready.');
                return;
            }
            streamButton.disabled = true;
            streamButton.textContent = 'Connecting...';
            showStreamState('Connecting...', 'Connecting to the video source.');
            let connection;
            try {
                pc = new RTCPeerConnection({
                    iceServers: [{ urls: 'stun:stun.l.google.com:19302' }]
                });
                connection = pc;
                connection.onconnectionstatechange = () => {
                    if (pc === connection && connection.connectionState === 'failed') {
                        endStream('Connection lost', 'The connection failed. Start the stream to reconnect.');
                        retryStream();
                    }
                };
                dataChannel = connection.createDataChannel('telemetry');

                connection.ontrack = (event) => {
                    if (pc !== connection) return;
                    streamVideo.srcObject = event.streams && event.streams[0]
                        ? event.streams[0]
                        : new MediaStream([event.track]);
                };

                connection.addTransceiver('video', { direction: 'recvonly' });
                const offer = await connection.createOffer();
                await connection.setLocalDescription(offer);

                await new Promise((resolve, reject) => {
                    if (connection.iceGatheringState === 'complete') {
                        resolve();
                        return;
                    }
                    const timeout = window.setTimeout(() => {
                        connection.removeEventListener('icegatheringstatechange', check);
                        reject(new Error('Timed out gathering WebRTC connection candidates.'));
                    }, 10000);
                    const check = () => {
                        if (connection.iceGatheringState === 'complete') {
                            window.clearTimeout(timeout);
                            connection.removeEventListener('icegatheringstatechange', check);
                            resolve();
                        }
                    };
                    connection.addEventListener('icegatheringstatechange', check);
                    check();
                });

                const resp = await fetch('/offer', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        sdp: connection.localDescription.sdp,
                        type: connection.localDescription.type
                    })
                });
                if (!resp.ok) {
                    const result = await resp.json().catch(() => ({}));
                    throw new Error(result.detail || `WebRTC signaling failed with HTTP ${resp.status}`);
                }
                await connection.setRemoteDescription(await resp.json());

                if (pc !== connection) return;
                streamButton.disabled = false;
                streamButton.textContent = 'Stop stream';
                if (!streamPlaceholder.hidden) showStreamState('Waiting for video...', 'Connected. Waiting for the first frame.');
            } catch (error) {
                if (connection && pc !== connection) return;
                endStream('Stream unavailable', error.message || 'Unable to connect. Try starting the stream again.');
                if (retryCount) retryStream();
                console.error('Unable to start WebRTC stream', error);
            }
        }  

        function pushSettings() {  
            const limit = parseFloat(document.getElementById('limitRange').value);  
            const dist = parseFloat(document.getElementById('distRange').value);  
            const confidence = parseInt(document.getElementById('confRange').value, 10) / 100;
            const l1 = parseInt(document.getElementById('l1Range').value);  
            const l2 = parseInt(document.getElementById('l2Range').value);  

            document.getElementById('limitLabel').innerText = limit + " km/h";  
            document.getElementById('distLabel').innerText = dist + " m";  
            document.getElementById('confLabel').innerText = Math.round(confidence * 100) + "%";
            document.getElementById('l1Label').innerText = l1 + " px";  
            document.getElementById('l2Label').innerText = l2 + " px";  
            document.getElementById('confRange').setAttribute('aria-valuetext', `${Math.round(confidence * 100)} percent`);
            document.getElementById('limitRange').setAttribute('aria-valuetext', `${limit} kilometers per hour`);
            document.getElementById('distRange').setAttribute('aria-valuetext', `${dist} meters`);
            document.getElementById('l1Range').setAttribute('aria-valuetext', `${l1} pixels`);
            document.getElementById('l2Range').setAttribute('aria-valuetext', `${l2} pixels`);

            const payload = JSON.stringify({  
                speed_limit: limit,  
                distance_m: dist,  
                conf: confidence,
                line1_y: l1,  
                calibrated: document.getElementById('speedCalibrated').checked,
                direction: document.getElementById('travelDirection').value,
                divider_x: Number(document.getElementById('dividerX').value),
                driver_side: document.getElementById('driverSide').value,
                line2_y: l2  
            });  

            if (ws && ws.readyState === WebSocket.OPEN) {  
                ws.send(payload);  
            } else if (dataChannel && dataChannel.readyState === 'open') {  
                dataChannel.send(payload);  
            }  
        }  

        function invalidateSpeedCalibration() {
            document.getElementById('speedCalibrated').checked = false;
            pushSettings();
        }

        function resetCameraSettings() {
            document.getElementById('speedCalibrated').checked = false;
            document.getElementById('travelDirection').value = 'either';
            document.getElementById('driverSide').value = 'off';
        }

        async function uploadVideoFile() {  
            const input = document.getElementById('videoFileInput');  
            if (!input.files || input.files.length === 0) return;  

            const file = input.files[0];  
            const formData = new FormData();  
            formData.append('file', file);  
            document.getElementById('uploadStatusText').innerText = "Uploading " + file.name + "...";  

            try {
                const resp = await fetch('/api/upload_video', { method: 'POST', body: formData });
                const result = await resp.json();
                if (!resp.ok) throw new Error(result.detail || `Upload failed (HTTP ${resp.status}).`);
                resetCameraSettings();
                showActiveSource(result.video_source, file.name);
            } catch (error) {
                document.getElementById('uploadStatusText').innerText = error.message || 'Upload failed.';
            } finally {
                input.value = '';
            }
        }  

        function showActiveSource(source, filename) {
            const name = {
                camera: 'camera',
                simulator: 'built-in simulator (demo)',
                uploaded_video: 'uploaded video'
            }[source];
            document.getElementById('uploadStatusText').innerText = name
                ? 'Active: ' + (source === 'uploaded_video' && filename ? filename : name)
                : 'Video pipeline unavailable.';
            document.getElementById('videoSourceStatus').textContent = 'Video source: ' + (name || 'unknown');
        }

        async function switchSourceMode(mode) {
            try {
                const response = await fetch('/api/switch_source?source=' + encodeURIComponent(mode), { method: 'POST' });
                const result = await response.json();
                if (!response.ok) throw new Error(result.detail || `Source change failed (HTTP ${response.status}).`);
                resetCameraSettings();
                showActiveSource(result.video_source);
            } catch (error) {
                document.getElementById('uploadStatusText').innerText = error.message || 'Source change failed.';
            }
        }  

        async function searchVahanRegistry() {  
            const q = document.getElementById('vahanSearchInput').value.trim();  
            if (!q) return;  
            const resp = await fetch('/api/vahan_lookup?query=' + encodeURIComponent(q));  
            const res = await resp.json();  
            const box = document.getElementById('vahanResultBox');  
            if (res.status === 'found' && res.results.length > 0) {  
                const rec = res.results[0];  
                const hsrpResp = await fetch('/api/hsrp_check?plate=' + encodeURIComponent(rec.plate));  
                const hsrpData = await hsrpResp.json();  
                box.style.display = 'block';  
                box.innerHTML = `  
                    <div style="color: var(--accent-cyan); font-weight: 700;">Plate: ${rec.plate} [HSRP: ${hsrpData.is_hsrp_compliant ? '✅ COMPLIANT' : '⚠️ NON-COMPLIANT'}]</div>  
                    <div><strong>Owner:</strong> ${escapeHtml(rec.owner_name)}</div>
                    <div><strong>Vehicle:</strong> ${escapeHtml(rec.make_model)} (${escapeHtml(rec.fuel_type)})</div>
                    <div><strong>Registration:</strong> ${escapeHtml(rec.state_name || 'Unknown')} (${escapeHtml(rec.district_code || 'RTO unknown')})</div>
                    <div><strong>RTO Office:</strong> ${escapeHtml(rec.dto_office)} (${escapeHtml(rec.district)})</div>
                    <div><strong>FASTag ID:</strong> ${escapeHtml(rec.fastag_id)}</div>
                    <div><strong>Insurance:</strong> ${escapeHtml(rec.insurance_status)} | <strong>PUC:</strong> ${escapeHtml(rec.puc_status)}</div>
                `;  
            } else {  
                box.style.display = 'block';  
                box.innerHTML = `<span style="color: var(--accent-red);">No matching record found in registry.</span>`;  
            }  
        }  

        async function postDashboardAction(path, payload) {
            try {
                const options = { method: 'POST' };
                if (payload !== undefined) {
                    options.headers = { 'Content-Type': 'application/json' };
                    options.body = JSON.stringify(payload);
                }
                const response = await fetch(path, options);
                const result = await response.json();
                if (!response.ok) {
                    throw new Error(typeof result.detail === 'string' ? result.detail : 'Request failed (HTTP ' + response.status + ').');
                }
                return result;
            } catch (error) {
                alert('Could not confirm the action. ' + error.message);
                return null;
            }
        }

        async function setSignalOverride(phase) {
            await postDashboardAction('/api/traffic_signal/override?phase=' + encodeURIComponent(phase));
        }

        async function toggleAdaptiveSignal() {
            await postDashboardAction('/api/traffic_signal/adaptive_toggle');
        }

        async function triggerGreenCorridor() {
            const res = await postDashboardAction('/api/green_corridor/trigger', { emergency_type: "AMBULANCE", vehicle_id: "AP-108-EMERGENCY" });
            if (!res) return;
            alert("🚨 " + res.status + " | Emergency Preemption Active for " + res.corridor_timeout_sec + "s");
        }

        async function cancelGreenCorridor() {
            if (!await postDashboardAction('/api/green_corridor/cancel')) return;
            alert("Green Corridor cancelled. System restored to normal adaptive cycle.");
        }

        async function submitCitizenReport() {
            const loc = document.getElementById('citizenLocationInput').value.trim();
            const desc = document.getElementById('citizenDescInput').value.trim();
            if (!loc || !desc) {
                alert("Please provide both location and description.");
                return;
            }
            const res = await postDashboardAction('/api/citizen/report_hazard', { location: loc, description: desc, report_type: "CITIZEN_HAZARD" });
            if (!res) return;
            alert("Citizen report submitted successfully! Tracking ID: " + res.report.report_id);
            document.getElementById('citizenLocationInput').value = '';
            document.getElementById('citizenDescInput').value = '';
        }

        async function triggerEmergencySOS() {
            const loc = document.getElementById('citizenLocationInput').value.trim() || "Active Surveillance Zone (Live GPS)";
            if (confirm("Create a local SOS demo record? No emergency service will be contacted.")) {
                const res = await postDashboardAction('/api/citizen/sos_alert', { location: loc, details: "Citizen Emergency Request from Dashboard" });
                if (!res) return;
                alert("Local SOS record created. No external service was contacted. Reference ID: " + res.event.report_id);
            }
        }

        async function exportCSV() {
            try {
                const response = await fetch(window.TRAFFIC_API_BASE + '/api/export_violations');
                if (!response.ok) throw new Error('CSV export failed. Check your viewer token.');
                const objectUrl = URL.createObjectURL(await response.blob());
                const link = document.createElement('a');
                link.href = objectUrl;
                link.download = 'Traffic_Violations_Report.csv';
                link.click();
                URL.revokeObjectURL(objectUrl);
            } catch (error) {
                alert(error.message);
            }
        }
