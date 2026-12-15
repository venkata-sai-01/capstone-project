import json
from pathlib import Path

from fastapi.responses import HTMLResponse

if __package__ == "src.web":
    from src.config import DASHBOARD_API_INTERFACE_URL, DASHBOARD_API_URL, DASHBOARD_UI_URL
else:
    from config import DASHBOARD_API_INTERFACE_URL, DASHBOARD_API_URL, DASHBOARD_UI_URL


DASHBOARD_STATIC_DIR = Path(__file__).resolve().parent / "static"


def _load_dashboard_template():
    template_path = Path(__file__).resolve().parent / "templates" / "dashboard.html"
    return template_path.read_text(encoding="utf-8")


def build_api_interface_page(openapi_schema, api_url, dashboard_url, local_demo_no_auth=False):
    schema_json = json.dumps(openapi_schema).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    api_base_json = json.dumps(api_url)
    dashboard_base_json = json.dumps(dashboard_url)
    page = r"""<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Traffic Safety API Explorer</title>
    <style>
        :root { color-scheme: light; --bg:#f4f7fb; --surface:#fff; --line:#e1e7ef; --text:#172033; --muted:#667085; --blue:#2459d3; --green:#137a52; --red:#b42318; }
        * { box-sizing:border-box }
        body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif }
        header { background:#fff; border-bottom:1px solid var(--line); padding:22px max(20px,calc((100vw - 1180px)/2)); display:flex; justify-content:space-between; align-items:center; gap:16px }
        h1 { margin:0; font-size:1.45rem } h2 { margin:0 0 8px } h3 { margin:0; font-size:1rem }
        main { max-width:1180px; margin:auto; padding:24px 20px 56px }
        p { margin:5px 0; color:var(--muted) }
        a { color:var(--blue); text-decoration:none } a:hover { text-decoration:underline }
        .toolbar,.operation,.intro { background:var(--surface); border:1px solid var(--line); border-radius:12px; box-shadow:0 3px 12px #182b4810 }
        .toolbar { padding:16px; display:grid; grid-template-columns:2fr 2fr 1fr; gap:12px; margin:18px 0 }
        label { display:block; font-size:.8rem; font-weight:650; color:var(--muted); margin-bottom:5px }
        input,textarea,button { font:inherit }
        input,textarea { width:100%; border:1px solid #cdd5df; border-radius:7px; padding:9px 10px; background:#fff; color:var(--text) }
        textarea { min-height:112px; resize:vertical; font:13px/1.5 ui-monospace,Consolas,monospace }
        button,.button { display:inline-flex; align-items:center; justify-content:center; border:1px solid #cbd5e1; border-radius:7px; padding:8px 12px; background:#fff; color:var(--text); cursor:pointer; font-weight:650 }
        button:hover,.button:hover { border-color:var(--blue); text-decoration:none }
        button.primary { background:var(--blue); border-color:var(--blue); color:#fff }
        .intro { padding:17px; margin-bottom:18px }
        .summary { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:10px; color:var(--muted); font-size:.88rem }
        #operations { display:grid; gap:10px }
        .operation { overflow:hidden }
        .operation summary { list-style:none; cursor:pointer; padding:14px 16px; display:flex; gap:10px; align-items:center }
        .operation summary::-webkit-details-marker { display:none }
        .method { min-width:76px; text-align:center; border-radius:6px; padding:4px 7px; font-size:.76rem; font-weight:800; letter-spacing:.03em; background:#edf2f7; color:#344054 }
        .method.get { background:#e8f1ff; color:#175cd3 } .method.post { background:#e8f8ef; color:#137a52 }
        .method.put,.method.patch { background:#fff5df; color:#a15c00 } .method.delete { background:#ffebe9; color:#b42318 }
        .method.websocket { background:#f1eafe; color:#6941c6 }
        .path { font:600 .91rem ui-monospace,Consolas,monospace; overflow-wrap:anywhere }
        .op-summary { color:var(--muted); margin-left:auto; font-size:.86rem; text-align:right }
        .details { border-top:1px solid var(--line); padding:16px }
        .description { margin:0 0 13px }
        .params { display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:10px; margin-bottom:12px }
        .param .location { font-size:.72rem; color:var(--muted); text-transform:uppercase }
        .body-editor { margin:12px 0 }
        .actions { display:flex; flex-wrap:wrap; gap:8px; align-items:center }
        .response { margin-top:12px; padding:12px; border-radius:8px; background:#f8fafc; border:1px solid var(--line); overflow:auto }
        .response strong.ok { color:var(--green) } .response strong.bad { color:var(--red) }
        pre { margin:8px 0 0; white-space:pre-wrap; overflow-wrap:anywhere; font:13px/1.5 ui-monospace,Consolas,monospace }
        .count { color:var(--muted); font-size:.88rem }
        @media(max-width:700px) { header { align-items:flex-start; flex-direction:column } .toolbar { grid-template-columns:1fr } .op-summary { display:none } }
    </style>
</head>
<body>
<header><div><h1>Traffic Safety API Explorer</h1><p>Browse and call every documented API operation.</p></div><a class="button" href="__DASHBOARD_URL__">Back to dashboard</a></header>
<main>
    <section class="intro">
        <h2>API catalogue</h2>
        <p>The endpoint list is generated from this service's live OpenAPI schema, so newly registered routes appear automatically. Requests run against the configured API server.</p>
        <div class="summary"><span id="count" class="count"></span><a id="docsLink" href="#">Open interactive Swagger docs</a><span>·</span><a id="schemaLink" href="#">Open raw OpenAPI schema</a></div>
    </section>
    <section class="toolbar" aria-label="API request settings">
        <div><label for="apiBase">API base URL</label><input id="apiBase" type="url" spellcheck="false"></div>
        <div><label for="token">Bearer token (optional)</label><input id="token" type="password" autocomplete="off" placeholder="Paste an access token for protected routes"></div>
        <div><label for="search">Filter endpoints</label><input id="search" type="search" placeholder="Path, method, or name"></div>
    </section>
    <div id="operations"></div>
</main>
<script>
const apiSchema = __OPENAPI_SCHEMA__;
const configuredApiBase = __API_BASE__;
const configuredDashboardUrl = __DASHBOARD_URL__;
const localDemoNoAuth = __LOCAL_DEMO_NO_AUTH__;
const baseInput = document.getElementById('apiBase');
const tokenInput = document.getElementById('token');
if (localDemoNoAuth && tokenInput) tokenInput.parentElement.hidden = true;
baseInput.value = configuredApiBase || window.location.origin;
document.querySelector('header .button').href = configuredDashboardUrl || window.location.origin;
document.getElementById('docsLink').href = new URL('/docs', baseInput.value).href;
document.getElementById('schemaLink').href = new URL('/openapi.json', baseInput.value).href;
if (localDemoNoAuth) {
    const notice = document.createElement('p');
    notice.textContent = 'Unauthenticated local-only demo mode is active.';
    document.querySelector('.intro').append(notice);
}
baseInput.addEventListener('change', () => {
    document.getElementById('docsLink').href = new URL('/docs', baseInput.value).href;
    document.getElementById('schemaLink').href = new URL('/openapi.json', baseInput.value).href;
});
const operationsRoot = document.getElementById('operations');
const httpMethods = new Set(['get','post','put','patch','delete','options','head']);
const methods = [];
for (const [path, pathItem] of Object.entries(apiSchema.paths || {})) {
    for (const method of httpMethods) {
        const operation = pathItem[method];
        if (operation) methods.push({path, method, operation, parameters:[...(pathItem.parameters || []), ...(operation.parameters || [])]});
    }
}
methods.sort((a,b) => a.path.localeCompare(b.path) || a.method.localeCompare(b.method));
document.getElementById('count').textContent = `${methods.length + 1} operations, including the telemetry WebSocket`;

function text(tag, value, className) {
    const node = document.createElement(tag);
    node.textContent = value || '';
    if (className) node.className = className;
    return node;
}
function resolveSchema(schema) {
    if (!schema) return {};
    if (schema.$ref) {
        const parts = schema.$ref.slice(2).split('/');
        const target = parts.reduce(
            (value, key) => value && value[key.replace(/~1/g, '/').replace(/~0/g, '~')],
            apiSchema
        );
        return resolveSchema(target);
    }
    if (schema.allOf) return Object.assign({}, ...schema.allOf.map(resolveSchema));
    return schema;
}
function exampleValue(schema, depth=0) {
    schema = resolveSchema(schema);
    if (schema.example !== undefined) return schema.example;
    if (schema.default !== undefined) return schema.default;
    if (schema.enum && schema.enum.length) return schema.enum[0];
    if (depth > 4) return null;
    if (schema.type === 'object' || schema.properties) {
        const value = {};
        for (const [key, property] of Object.entries(schema.properties || {})) {
            if (!schema.required || schema.required.includes(key)) value[key] = exampleValue(property, depth+1);
        }
        return value;
    }
    if (schema.type === 'array') return [];
    if (schema.type === 'integer' || schema.type === 'number') return schema.minimum || 0;
    if (schema.type === 'boolean') return false;
    if (schema.type === 'string') return '';
    return {};
}
function addParamField(container, parameter) {
    const wrap = document.createElement('div');
    wrap.className = 'param';
    const label = text('label', parameter.name + (parameter.required ? ' *' : ''));
    label.htmlFor = `param-${parameter.in}-${parameter.name}`;
    const input = document.createElement('input');
    input.id = label.htmlFor;
    input.dataset.name = parameter.name;
    input.dataset.location = parameter.in;
    input.required = Boolean(parameter.required);
    const schema = resolveSchema(parameter.schema);
    input.placeholder = schema.description || (schema.enum ? schema.enum.join(', ') : '');
    if (schema.default !== undefined) input.value = schema.default;
    else if (schema.enum && schema.enum.length) input.value = schema.enum[0];
    const location = text('div', parameter.in, 'location');
    wrap.append(label, input, location);
    container.append(wrap);
}
function makeCard(item) {
    const {path, method, operation, parameters} = item;
    const card = document.createElement('details');
    card.className = 'operation';
    const summary = document.createElement('summary');
    summary.append(text('span', method.toUpperCase(), `method ${method}`), text('span', path, 'path'),
        text('span', operation.summary || (operation.tags || []).join(', ') || 'API operation', 'op-summary'));
    card.append(summary);
    const details = document.createElement('div');
    details.className = 'details';
    const description = text('p', operation.description || '', 'description');
    if (description.textContent) details.append(description);
    const fields = document.createElement('div');
    fields.className = 'params';
    parameters.forEach(parameter => addParamField(fields, parameter));
    if (fields.childElementCount) details.append(fields);
    const requestBody = operation.requestBody;
    const content = requestBody && requestBody.content || {};
    const mediaType = Object.keys(content)[0] || '';
    const bodyEditor = document.createElement('div');
    bodyEditor.className = 'body-editor';
    let bodyInput = null;
    let formFields = [];
    if (mediaType === 'multipart/form-data' || mediaType === 'application/x-www-form-urlencoded') {
        const schema = resolveSchema(content[mediaType].schema);
        for (const [name, propertySchema] of Object.entries(schema.properties || {})) {
            const wrap = document.createElement('div');
            wrap.className = 'param';
            const label = text('label', name + ((schema.required || []).includes(name) ? ' *' : ''));
            const input = document.createElement('input');
            input.dataset.name = name;
            input.dataset.file = propertySchema.format === 'binary' ? 'true' : 'false';
            input.type = propertySchema.format === 'binary' ? 'file' : 'text';
            input.required = (schema.required || []).includes(name);
            if (propertySchema.default !== undefined) input.value = propertySchema.default;
            wrap.append(label, input);
            formFields.push(input);
            bodyEditor.append(wrap);
        }
    } else if (requestBody || ['post','put','patch'].includes(method)) {
        bodyEditor.append(text('label', `Request body${mediaType ? ` · ${mediaType}` : ' · application/json'}`));
        bodyInput = document.createElement('textarea');
        bodyInput.spellcheck = false;
        bodyInput.value = JSON.stringify(requestBody ? exampleValue(content[mediaType].schema) : {}, null, 2);
        bodyEditor.append(bodyInput);
    }
    if (bodyEditor.childElementCount) details.append(bodyEditor);
    const actions = document.createElement('div');
    actions.className = 'actions';
    const send = text('button', 'Send request', 'primary');
    send.type = 'button';
    actions.append(send);
    const response = document.createElement('div');
    response.className = 'response';
    response.hidden = true;
    details.append(actions, response);
    card.append(details);
    send.addEventListener('click', async event => {
        event.preventDefault();
        try {
            let requestPath = path.replace(/\{([^}]+)\}/g, (_, name) => {
                const input = [...fields.querySelectorAll('input')].find(field => field.dataset.location === 'path' && field.dataset.name === name);
                if (!input || !input.value) throw new Error(`Enter the required path parameter: ${name}`);
                return encodeURIComponent(input.value);
            });
            const url = new URL(requestPath.replace(/^\/+/, ''), baseInput.value.replace(/\/?$/, '/'));
            for (const input of fields.querySelectorAll('input')) {
                if (!input.value) {
                    if (input.required) throw new Error(`Enter the required ${input.dataset.location} parameter: ${input.dataset.name}`);
                    continue;
                }
                if (input.dataset.location === 'query') url.searchParams.set(input.dataset.name, input.value);
            }
            const headers = {};
            for (const input of fields.querySelectorAll('input')) {
                if (input.dataset.location === 'header' && input.value) headers[input.dataset.name] = input.value;
            }
            const token = localDemoNoAuth ? '' : document.getElementById('token').value.trim();
            if (token) headers.Authorization = `Bearer ${token}`;
            const init = {method:method.toUpperCase(), headers};
            if (formFields.length) {
                if (mediaType === 'application/x-www-form-urlencoded') {
                    const form = new URLSearchParams();
                    for (const input of formFields) {
                        if (input.value) form.append(input.dataset.name, input.value);
                    }
                    init.headers['Content-Type'] = mediaType;
                    init.body = form;
                } else {
                    const form = new FormData();
                    for (const input of formFields) {
                        if (input.dataset.file === 'true') {
                            if (input.files[0]) form.append(input.dataset.name, input.files[0]);
                        } else if (input.value) form.append(input.dataset.name, input.value);
                    }
                    init.body = form;
                }
            } else if (bodyInput) {
                const value = bodyInput.value.trim();
                if (value) {
                    init.headers['Content-Type'] = mediaType || 'application/json';
                    init.body = value;
                }
            }
            response.hidden = false;
            response.replaceChildren(text('strong', 'Sending…'));
            const result = await fetch(url, init);
            const responseText = await result.text();
            let formatted = responseText;
            try { formatted = JSON.stringify(JSON.parse(responseText), null, 2); } catch {}
            response.replaceChildren(text('strong', `${result.status} ${result.statusText}`, result.ok ? 'ok' : 'bad'), text('pre', formatted));
        } catch (error) {
            response.hidden = false;
            response.replaceChildren(text('strong', 'Request could not be sent', 'bad'), text('pre', error.message));
        }
    });
    return card;
}
methods.forEach(item => operationsRoot.append(makeCard(item)));
const websocketItem = document.createElement('details');
websocketItem.className = 'operation';
const websocketSummary = document.createElement('summary');
websocketSummary.append(text('span', 'WEBSOCKET', 'method websocket'), text('span', '/ws/telemetry', 'path'), text('span', 'Live telemetry settings', 'op-summary'));
websocketItem.append(websocketSummary);
const websocketDetails = document.createElement('div');
websocketDetails.className = 'details';
websocketDetails.append(text('p', 'Connect to the telemetry socket and send a JSON settings object. The socket accepts speed_limit, distance_m, conf, line1_y, and line2_y.'));
const websocketBody = document.createElement('textarea');
websocketBody.value = JSON.stringify({speed_limit:60,distance_m:20,conf:0.4,line1_y:240,line2_y:520}, null, 2);
const websocketButton = text('button', 'Connect and send settings', 'primary');
websocketButton.type = 'button';
const websocketResponse = document.createElement('div');
websocketResponse.className = 'response';
websocketResponse.hidden = true;
websocketDetails.append(websocketBody, websocketButton, websocketResponse);
websocketItem.append(websocketDetails);
operationsRoot.append(websocketItem);
websocketButton.addEventListener('click', event => {
    event.preventDefault();
    try {
        const settings = JSON.parse(websocketBody.value);
        const apiUrl = new URL(baseInput.value);
        apiUrl.protocol = apiUrl.protocol === 'https:' ? 'wss:' : 'ws:';
        apiUrl.pathname = '/ws/telemetry';
        apiUrl.search = '';
        const socket = new WebSocket(apiUrl);
        websocketResponse.hidden = false;
        websocketResponse.replaceChildren(text('strong', 'Connecting…'));
        socket.addEventListener('open', () => {
            const token = localDemoNoAuth ? '' : document.getElementById('token').value.trim();
            if (!localDemoNoAuth && !token) {
                socket.close();
                websocketResponse.replaceChildren(text('strong', 'Enter a viewer or operator token first.', 'bad'));
                return;
            }
            if (!localDemoNoAuth) socket.send(JSON.stringify({type:'auth', token}));
        }, {once:true});
        socket.addEventListener('message', event => {
            const message = JSON.parse(event.data);
            if (message.type !== 'authenticated') return;
            if (!['operator','admin'].includes(message.role)) {
                websocketResponse.replaceChildren(text('strong', 'An operator token is required to change telemetry settings.', 'bad'));
                socket.close();
                return;
            }
            socket.send(JSON.stringify(settings));
            websocketResponse.replaceChildren(text('strong', 'Authenticated; settings sent.', 'ok'));
            window.setTimeout(() => socket.close(), 700);
        });
        socket.addEventListener('error', () => websocketResponse.replaceChildren(text('strong', 'WebSocket connection failed.', 'bad')), {once:true});
    } catch (error) {
        websocketResponse.hidden = false;
        websocketResponse.replaceChildren(text('strong', 'Request could not be sent', 'bad'), text('pre', error.message));
    }
});
document.getElementById('search').addEventListener('input', event => {
    const query = event.target.value.trim().toLowerCase();
    for (const card of operationsRoot.children) card.hidden = !card.textContent.toLowerCase().includes(query);
});
</script>
</body>
</html>""".replace("__OPENAPI_SCHEMA__", schema_json).replace("__API_BASE__", api_base_json).replace(
        "__DASHBOARD_URL__", dashboard_base_json
    ).replace("__LOCAL_DEMO_NO_AUTH__", json.dumps(local_demo_no_auth))
    if local_demo_no_auth:
        token_start = page.index('        <div><label for="token"')
        token_end = page.index('        <div><label for="search"', token_start)
        page = (
            page[:token_start]
            + '        <div>Unauthenticated local-only demo mode; no API token is required.</div>\n'
            + page[token_end:]
        )
    return HTMLResponse(page)


def build_dashboard_page(api_url, api_interface_url, local_demo_no_auth=False):
    dashboard_html = _load_dashboard_template()
    if local_demo_no_auth:
        access_start = dashboard_html.index('            <label for="dashboardAccessToken"')
        access_end = dashboard_html.index('        </div>', access_start)
        dashboard_html = (
            dashboard_html[:access_start]
            + '            <span id="dashboardAccessStatus" role="status">UNAUTHENTICATED LOCAL-ONLY DEMO — no API token required.</span>\n'
            + dashboard_html[access_end:]
        )
    dashboard_bootstrap = f"""<script>
window.TRAFFIC_API_BASE = {json.dumps(api_url)} || window.location.origin;
window.TRAFFIC_API_INTERFACE_URL = {json.dumps(api_interface_url)};
window.TRAFFIC_AUTH_TOKEN = '';
window.TRAFFIC_AUTH_ROLE = '';
window.TRAFFIC_LOCAL_DEMO_NO_AUTH = {json.dumps(local_demo_no_auth)};
window.setDashboardAccessMessage = (message, isError = false) => {{
    const status = document.getElementById('dashboardAccessStatus');
    if (status) {{
        status.textContent = message;
        status.style.color = isError ? 'var(--accent-red)' : 'var(--accent-gold)';
    }}
}};
window.setDashboardAccessToken = async () => {{
    if (window.TRAFFIC_LOCAL_DEMO_NO_AUTH) return;
    const input = document.getElementById('dashboardAccessToken');
    const token = input.value.trim();
    if (!token) {{
        window.TRAFFIC_AUTH_TOKEN = '';
        window.TRAFFIC_AUTH_ROLE = '';
        window.setDashboardAccessMessage('Enter the viewer or operator token from the project .env file.', true);
        if (window.dashboardTelemetrySocket) window.dashboardTelemetrySocket.close();
        return;
    }}
    window.setDashboardAccessMessage('Checking token with the API…');
    try {{
        const headers = new Headers({{Authorization: `Bearer ${{token}}`}});
        const response = await dashboardFetch(new URL('/api/auth/session', window.TRAFFIC_API_BASE), {{headers, cache: 'no-store'}});
        if (!response.ok) {{
            const result = await response.json().catch(() => ({{}}));
            throw new Error(result.detail || `The API rejected the token (HTTP ${{response.status}}). Restart the app if you generated tokens while it was running.`);
        }}
        const session = await response.json();
        window.TRAFFIC_AUTH_TOKEN = token;
        window.TRAFFIC_AUTH_ROLE = session.role;
        window.setDashboardAccessMessage(
            ['operator','admin'].includes(session.role)
                ? 'Connected as operator. Protected reads and controls are enabled.'
                : 'Connected as viewer. Reads are enabled; use the operator token for uploads, streams, and controls.'
        );
        if (window.dashboardTelemetrySocket) window.dashboardTelemetrySocket.close();
        else if (window.startDashboardTelemetry) window.startDashboardTelemetry();
    }} catch (error) {{
        window.TRAFFIC_AUTH_TOKEN = '';
        window.TRAFFIC_AUTH_ROLE = '';
        window.setDashboardAccessMessage(error.message || 'Could not authenticate with the API.', true);
        if (window.dashboardTelemetrySocket) window.dashboardTelemetrySocket.close();
    }}
}};
document.addEventListener('DOMContentLoaded', () => {{
    if (window.TRAFFIC_LOCAL_DEMO_NO_AUTH) {{
        window.TRAFFIC_AUTH_TOKEN = '';
        window.TRAFFIC_AUTH_ROLE = 'operator';
        const input = document.getElementById('dashboardAccessToken');
        if (input) {{
            input.hidden = true;
            input.previousElementSibling.hidden = true;
            input.nextElementSibling.hidden = true;
        }}
        window.setDashboardAccessMessage('Unauthenticated local-only demo mode is active.');
        if (window.startDashboardTelemetry) window.startDashboardTelemetry();
    }} else {{
        window.setDashboardAccessMessage('Enter a viewer or operator token. It is held only in this page.');
    }}
}});
const dashboardFetch = window.fetch.bind(window);
window.fetch = (input, init) => {{
    if (typeof input === 'string' && input.startsWith('/')) {{
        input = new URL(input, window.TRAFFIC_API_BASE).href;
    }}
    const requestUrl = input instanceof Request ? input.url : String(input);
    const headers = new Headers(init && init.headers || (input instanceof Request ? input.headers : undefined));
    const apiOrigin = new URL(window.TRAFFIC_API_BASE).origin;
    const target = new URL(requestUrl, window.location.href);
    const isApiRequest = target.origin === apiOrigin;
    const isPublicRequest = ['/api/auth/login', '/', '/api/health', '/api/system/overview'].includes(target.pathname);
    const method = (init && init.method || (input instanceof Request ? input.method : 'GET')).toUpperCase();
    if (isApiRequest && !isPublicRequest && !window.TRAFFIC_LOCAL_DEMO_NO_AUTH && !window.TRAFFIC_AUTH_TOKEN) {{
        window.setDashboardAccessMessage('Access required. Enter a token from .env and click Connect; operator access is required for this action.', true);
        return Promise.resolve(new Response(JSON.stringify({{detail: 'Connect with a viewer or operator token first.'}}), {{
            status: 401,
            headers: {{'Content-Type': 'application/json'}}
        }}));
    }}
    if (isApiRequest && !isPublicRequest && !window.TRAFFIC_LOCAL_DEMO_NO_AUTH && method !== 'GET' && target.pathname !== '/api/auth/logout' && !['operator','admin'].includes(window.TRAFFIC_AUTH_ROLE)) {{
        window.setDashboardAccessMessage('This action requires an operator token. Connect with the operator token from .env.', true);
        return Promise.resolve(new Response(JSON.stringify({{detail: 'Operator access is required.'}}), {{
            status: 403,
            headers: {{'Content-Type': 'application/json'}}
        }}));
    }}
    if (isApiRequest && !isPublicRequest && window.TRAFFIC_AUTH_TOKEN) {{
        headers.set('Authorization', `Bearer ${{window.TRAFFIC_AUTH_TOKEN}}`);
    }}
    return dashboardFetch(input, {{...init, headers}}).then(async response => {{
        if (isApiRequest && (response.status === 401 || response.status === 403)) {{
            let detail = `The API rejected this request (HTTP ${{response.status}}).`;
            try {{
                const body = await response.clone().json();
                if (body.detail) detail = body.detail;
            }} catch {{}}
            window.setDashboardAccessMessage(
                `${{detail}} Check the token role and restart the API if credentials were changed while it was running.`,
                true
            );
            if (response.status === 401) {{
                window.TRAFFIC_AUTH_TOKEN = '';
                window.TRAFFIC_AUTH_ROLE = '';
                const tokenInput = document.getElementById('dashboardAccessToken');
                if (tokenInput) tokenInput.value = '';
                if (window.dashboardTelemetrySocket) window.dashboardTelemetrySocket.close();
            }}
        }}
        return response;
    }});
}};
const DashboardWebSocket = window.WebSocket;
window.WebSocket = class extends DashboardWebSocket {{
    constructor(url, protocols) {{
        const target = new URL(url, window.location.href);
        if (target.host === window.location.host) {{
            const api = new URL(window.TRAFFIC_API_BASE);
            target.protocol = api.protocol === 'https:' ? 'wss:' : 'ws:';
            target.host = api.host;
        }}
        if (protocols === undefined) {{
            super(target.href);
        }} else {{
            super(target.href, protocols);
        }}
    }}
}};
</script>"""
    dashboard_html = dashboard_html.replace("</head>", dashboard_bootstrap + "</head>", 1)
    return dashboard_html
