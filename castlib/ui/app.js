/* cast-tv UI: one Alpine component over /api. Polls /api/status every 1.5 s
   (one request in flight at a time, 5 s between retries while the server is
   away). The selection lives here only, in memory, in the order it was ticked. */

const POLL_MS = 1500;
const OFFLINE_POLL_MS = 5000;
const POLL_TIMEOUT_MS = 8000;
const SOURCES = [
  { name: 'gopro', label: 'GoPro' },
  { name: 'onedrive', label: 'OneDrive' },
  { name: 'gphotos', label: 'Google Photos' },
  { name: 'nextcloud', label: 'Nextcloud' },
  { name: 'folders', label: 'Folders', hostOnly: true },   // this computer only: never shown on the phone
];
const GATES = {
  gopro: {
    title: 'Connect GoPro',
    body: 'A gopro.com window opens on the computer running cast-tv. Sign in in that window. cast-tv then uses that browser session to access your GoPro media and closes the window.',
    cta: 'Open gopro.com',
    again: 'Open gopro.com again',
    note: 'The session is kept in ~/.config/cast-tv (Windows: %APPDATA%\\cast-tv), readable by you only.',
    window: true,            // the hand-off: a window on the host; the paste appears only on detail.fallback
    expired: 'cast-tv couldn’t access your GoPro media with this session.',
    expiredBody: 'Open gopro.com again to reconnect.',
  },
  onedrive: {
    title: 'Connect OneDrive',
    body: 'Sign in once with a code you type on any device — this phone included. The sign-in refreshes itself for about 90 days.',
    cta: 'Connect',
    note: 'Files.Read · offline_access · User.Read',
    expired: 'The OneDrive sign-in expired',
    expiredBody: 'Microsoft no longer accepts the stored sign-in (revoked, or older than 90 days). This list is what was fetched last; connect again to keep going.',
  },
  gphotos: {
    title: 'Connect Google Photos',
    body: 'Google Photos cannot be browsed. Consent in this computer’s browser; then pick photos in Google’s own picker from any device, this phone included. While cast-tv’s Google app is in testing, Google asks again about once a week.',
    cta: 'Connect',
    note: 'photospicker.mediaitems.readonly',
    expired: 'The Google Photos consent expired',
    expiredBody: 'Google no longer accepts the stored consent (revoked, or the test-user token ran out). These are the picks of this session; connect again to keep going.',
  },
  nextcloud: {
    title: 'Connect Nextcloud',
    body: 'Type the address of your Nextcloud server and press Connect. Then open the link on any device — this phone included — sign in to Nextcloud and grant access. Nothing to copy.',
    cta: 'Connect',
    address: true,           // the address is typed before a flow; Connect again reuses the stored one
    note: 'cast-tv gets its own app password, listed under Settings → Security on your Nextcloud server, where it can be revoked.',
    expired: 'The Nextcloud sign-in is no longer valid',
    expiredBody: 'The server no longer accepts cast-tv’s app password (revoked under Settings → Security, or removed). This list is what was fetched last; connect again to keep going.',
  },
  folders: {
    title: 'Add a folder',
    body: 'Add a folder on this computer: its films and photos, and those in its subfolders, appear here. This tab is on this computer only; the phone never sees it.',
    folder: true,            // the folder form (Choose folder…, a typed path) instead of a Connect button
    note: '',
  },
};
// a list request that answered this way means the sign-in is gone: the status is fetched at once
const AUTH_CODES = ['token_rejected', 'no_token', 'refresh_rejected', 'graph_unauthorized', 'picker_unauthorized', 'nextcloud_unauthorized'];
const ACTIVE = ['preparing', 'starting', 'playing', 'paused'];

async function api(method, path, body, opts) {
  const init = { method, headers: { 'Accept': 'application/json' }, credentials: 'same-origin' };
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  } else if (method === 'POST') {
    init.headers['Content-Type'] = 'application/json';
    init.body = '{}';
  }
  let timer = null;
  if (opts && opts.timeout) {              // the polls give up; user actions (discover, cast) wait
    const ctl = new AbortController();
    init.signal = ctl.signal;
    timer = setTimeout(() => ctl.abort(), opts.timeout);
  }
  let r;
  try { r = await fetch(path, init); } finally { if (timer) clearTimeout(timer); }
  let data = null;
  try { data = await r.json(); } catch (e) { data = null; }
  if (!r.ok) {
    const err = (data && data.error) || { code: 'http_' + r.status, message: 'cast-tv answered ' + r.status };
    throw err;
  }
  return data;
}

function castTv() {
  return {
    status: { tv: null, tvs: [], interfaces: [], cast: null, show: null, sources: {}, session: [], errors: 0, settings: { interval: 8 }, firewall_hint: '', firewall_blocked: null, firewall_advice: '', host: false, window: false },
    errors: [],
    lists: {},               // per source: { items, next, loaded, loading, error }
    disconnecting: '',      // the source whose Disconnect is under way: its gate says so meanwhile
    tokenInput: '',
    linkInput: '',
    serverInput: '',         // the Nextcloud address field, prefilled once from detail.server
    _serverTouched: false,   // the owner typed in it: the poll never overwrites what they typed
    pickNote: '',            // the outcome of the last pick that did not land (timeout, error)
    linkNote: '',            // why the last pasted share link was refused; the status poll leaves it alone
    quitNote: '',            // what the last Quit answered; the status poll leaves it alone
    menuNote: '',            // what the last menu-entry action answered; the status poll leaves it alone
    folderInput: '',         // the path typed into the Folders form
    folderNote: '',          // why the last Add or Choose folder did not go through; only the next attempt clears it
    confirmRemove: '',       // the root id whose Remove waits for a second click; '*' for Remove all folders
    qrOpen: '',              // the phone address whose QR code is shown
    _qr: {},                 // address -> its QR code as one SVG path, made once
    ended: false,            // Quit went through: cast-tv is gone, nothing is polled any more
    _picksSeq: null,         // picks_seq of the Google Photos list this page has fetched
    chooser: null,           // key of the tile whose variant chooser is open
    selection: [],
    tab: 'gopro',
    filter: 'all',
    interval: 8,
    presets: [3, 5, 8, 12, 20],
    tvMenu: false,
    manualIp: '',
    panel: false,
    toast: '',
    offline: false,
    busy: { discover: false, connect: false, show: false, stop: false, cast: false, quit: false, menu: false, folder: false },
    gateNote: {},
    dismissedCast: null,
    dismissedShowId: null,
    sourceTabs: SOURCES,
    _timer: null,
    _toastTimer: null,
    _refreshing: false,
    _retryAt: 0,
    _errorsSeq: 0,           // errors_seq of the list last fetched successfully
    _verified: {},           // sources whose stored token this page already asked to verify
    _readyMarked: false,     // the Ready mark went out (s16): once per page, after the first status is on screen
    _initialized: false,
    _initialTabEntered: false,

    async init() {
      if (this._initialized) return;
      this._initialized = true;
      this.$watch('tab', t => this.enterTab(t));
      this._timer = setInterval(() => {
        if (document.visibilityState === 'hidden') return;
        if (this.offline && Date.now() < this._retryAt) return;   // slower while the server is away
        this.refresh();
      }, POLL_MS);
      document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') this.refresh(); });
      await this.refresh();
    },

    async refresh() {
      if (this.ended) return;               // after Quit the server is gone on purpose: no "not answering" banner
      if (this._refreshing) return;         // one status request in flight: an old answer never lands on a newer one
      this._refreshing = true;
      try {
        const s = await api('GET', '/api/status', undefined, { timeout: POLL_TIMEOUT_MS });
        this.watchSources(s);
        this.status = s;
        this.prefillServer(s);
        this.offline = false;
        if (s.settings && typeof s.settings.interval === 'number') this.interval = s.settings.interval;
        this.watchPicks(s);
        if (this._initialized && !this._initialTabEntered) {
          this._initialTabEntered = true;
          this.enterTab(this.tab);
        }
        this.ensureList(this.tab);
        this.markReady(s);
        // errors_seq grows past the ring's size; a failed list fetch leaves _errorsSeq behind, so it is retried
        if (this.panel || (s.errors_seq || 0) !== this._errorsSeq) await this.loadErrors();
      } catch (e) {
        this.offline = true;
        this._retryAt = Date.now() + OFFLINE_POLL_MS;
      } finally {
        this._refreshing = false;
      }
    },

    // The Ready mark for packaging/startup_time.py: the first status that arrived is assigned; once Alpine
    // has rendered it ($nextTick) and two frames have been painted, the page tells the server, once.
    // A failed refresh never gets here, so a later success marks instead. Only the computer's own page
    // posts (status.host); the post is not awaited, so the errors fetch after it does not delay it.
    markReady(s) {
      if (this._readyMarked || !s || !s.host) return;
      this._readyMarked = true;
      const frame = typeof requestAnimationFrame === 'function' ? requestAnimationFrame : (cb => setTimeout(cb, 16));
      const post = () => { api('POST', '/api/ready').catch(() => {}); };
      const after = typeof this.$nextTick === 'function' ? (cb => this.$nextTick(cb)) : (cb => setTimeout(cb, 0));
      after(() => frame(() => frame(post)));
    },

    async loadErrors() {
      try {
        const d = await api('GET', '/api/errors', undefined, { timeout: POLL_TIMEOUT_MS });
        this.errors = (d.errors || []).slice().reverse();
        this._errorsSeq = d.seq || 0;
      } catch (e) { /* the status poll reports the outage */ }
    },

    // ------------------------------------------------------------ TV
    tvLabel() {
      const tv = this.status.tv;
      if (!tv || !tv.ip) return this.busy.discover || this.status.discovering ? 'Searching…' : 'No TV';
      return tv.name || tv.ip;
    },
    tvTitle() {
      const tv = this.status.tv;
      if (!tv || !tv.ip) return 'No TV selected';
      return tv.name + ' · ' + tv.ip + ' · ' + tv.state;
    },
    tvDot() {
      const tv = this.status.tv;
      if (this.busy.discover || this.status.discovering) return 'busy';
      if (!tv || !tv.ip) return '';
      return tv.state === 'ready' ? 'ready' : (tv.state === 'unreachable' ? 'unreachable' : '');
    },
    async rediscover() {
      this.busy.discover = true;
      try {
        const d = await api('POST', '/api/tv/discover');
        this.status.tvs = d.tvs;
        this.status.tv = d.tv;
        this.status.interfaces = d.interfaces || [];
        if (!d.tv || !d.tv.ip) this.flash('No DLNA renderer answered.');
      } catch (e) { this.flash(e.message); }
      this.busy.discover = false;
      this.tvMenu = false;
    },
    async selectTv(ip) {
      if (!ip) return;
      try {
        const d = await api('POST', '/api/tv/select', { ip });
        this.status.tv = d.tv;
        this.tvMenu = false;
        this.manualIp = '';
      } catch (e) { this.flash(e.message); }
    },

    // ------------------------------------------------------------ sources
    source(name) { return (this.status.sources && this.status.sources[name]) || null; },
    // a source that has just become connected holds a new credential: its list is fetched again.
    // A round that ended without one (cancelled, closed, timed out, failed to open) keeps the last
    // list, so an expired banner still sits over it. Called with the new status before it lands.
    watchSources(s) {
      for (const src of SOURCES) {
        const before = this.source(src.name), after = s.sources && s.sources[src.name];
        const fresh = !!after && after.state === 'connected' && !(before && before.state === 'connected');
        if (fresh && this.lists[src.name]) this.lists[src.name].loaded = false;
      }
    },
    connected(name) {
      const s = this.source(name);
      return !!s && s.state === 'connected';
    },
    expired(name) {
      const s = this.source(name);
      return !!s && s.state === 'expired';
    },
    sourceHint(name) {
      const s = this.source(name);
      if (!s) return 'not connected';
      if (s.state === 'connected') {
        const d = s.detail || {};
        if (d.account || d.age) return d.account || d.age;
        if (typeof d.picks === 'number') return d.picks ? d.picks + ' picked' : 'nothing picked yet';
        if (Array.isArray(d.roots)) return d.roots.length === 1 ? '1 folder' : d.roots.length + ' folders';
        return 'connected';
      }
      if (s.state === 'expired') return this.gate(name).window ? 'reconnect needed' : 'sign-in expired';
      if (s.state === 'connecting') {
        const step = s.detail && s.detail.step;
        if (step === 'browser') return 'gopro.com window open…';
        if (step === 'login') return 'waiting for access…';
        return step === 'code' ? 'enter the code…' : (step === 'consent' ? 'waiting for consent…' : 'connecting…');
      }
      if (s.detail && s.detail.stored) return 'checking…';
      return name === 'folders' ? 'no folders' : 'not connected';
    },
    // the tabs this page shows: a host-only source (Folders) only on the computer running cast-tv
    visibleTabs() { return SOURCES.filter(s => !s.hostOnly || !!this.status.host); },
    headerLine(name) {
      const d = this.source(name) && this.source(name).detail;
      if (!d) return '';
      return d.age || (d.account ? 'signed in as ' + d.account : '');
    },
    // a multi-step sign-in in progress: the gate shows the code (OneDrive), the consent link (Google)
    // or the waiting line for the gopro.com window on the host
    connecting(name) {
      const s = this.source(name);
      return !!s && s.state === 'connecting' && !!s.detail && ['code', 'consent', 'browser', 'login'].includes(s.detail.step);
    },
    connectStep(name) {
      const s = this.source(name);
      return (s && s.detail && s.detail.step) || '';
    },
    // how the last round ended, from the status poll (never a user-action message: that is gateNote)
    flowError(name) {
      const s = this.source(name);
      const d = s && s.detail;
      const e = d && d.flow_error;
      if (!e) return '';
      if (d.fallback && (e.code === 'no_browser' || e.code === 'browser_failed')) return '';   // the fallback block carries that reason
      return String(e.message || '').split('\n')[0];
    },
    // GoPro: no window could be opened here, so the paste applies; the steps come from the server, one source of truth
    fallback(name) {
      const s = this.source(name);
      return (s && s.detail && s.detail.fallback) || null;
    },
    fallbackText(name) {
      const f = this.fallback(name);
      if (!f) return '';
      const reason = String(f.reason || '').trim().replace(/\.$/, '');
      return reason + '. A token pasted from a signed-in browser works instead:';   // the server's sentence already says why
    },
    openWindow(name) { this.connect(name, { fresh: true }); },
    expiredText(name) {
      const g = this.gate(name);
      if (g.window) return g.expired + ' ' + g.expiredBody;    // the decided sentence, no times
      const s = this.source(name);
      const e = s && s.detail && s.detail.error;
      return (e && String(e.message || '').split('\n')[0]) || 'The sign-in is no longer valid. Connect again.';
    },
    cancelConnect(name) { this.connect(name, { cancel: true }); },
    // Nextcloud: the address field before a flow; never while expired or while a sign-in is stored but not
    // yet checked (Connect posts {} and checks it again: a fresh flow would leave the old app password live)
    addressForm(name) {
      const s = this.source(name);
      const stored = !!s && !!s.detail && !!s.detail.stored;
      return !!this.gate(name).address && !this.connecting(name) && !this.expired(name) && !stored;
    },
    prefillServer(s) {
      const n = s.sources && s.sources.nextcloud;
      const last = n && n.detail && n.detail.server;
      if (last && !this._serverTouched && !this.serverInput) this.serverInput = last;
    },
    copyLogin(name) {                                           // the link itself: Login Flow v2 has no code
      const s = this.source(name);
      if (s && s.detail && s.detail.login_url) this.copy(s.detail.login_url, 'link');
    },
    connectServer(name) {
      const server = this.serverInput.trim();
      if (!server) return;
      this.connect(name, { server });
    },
    // the revoke on Disconnect did not go through: the server may still list cast-tv (from the status)
    revokeError(name) {
      const s = this.source(name);
      const e = s && s.detail && s.detail.revoke_error;
      return e ? String(e.message || '').split('\n')[0] : '';
    },
    // a signed-in tab (connected, expired, or stored but not yet checked) can be disconnected
    canDisconnect(name) {
      const s = this.source(name);
      return this.connected(name) || this.expired(name) || (!!s && !!s.detail && !!s.detail.stored);
    },
    // the list goes at once: the server forgets the credential first and may take a while to revoke it
    async disconnect(name) {
      if (this.busy.connect || this.disconnecting) return;
      this.disconnecting = name;
      if (name === 'folders') this.confirmRemove = '';
      delete this.lists[name];                                    // the gate shows: listVisible needs a list
      this.selection = this.selection.filter(it => it.source !== name);
      delete this._verified[name];
      this.gateNote[name] = '';
      this.chooser = null;
      if (name === 'nextcloud') this._serverTouched = false;
      try {
        const st = await api('POST', '/api/sources/' + name + '/disconnect');
        if (st && st.state) this.status.sources = Object.assign({}, this.status.sources, { [name]: st });
        await this.refresh();
      } catch (e) {
        this.flash(String(e.message || '').split('\n')[0] || 'Disconnect did not go through.');
        await this.refresh();
      }
      this.disconnecting = '';
    },
    gate(name) { return GATES[name] || { title: 'Connect ' + name, body: '', cta: 'Connect', note: '' }; },
    // entering a tab verifies a stored-but-unverified token once, and fetches the list once connected
    enterTab(name) {
      this.chooser = null;
      const s = this.source(name);
      if (!s) return;
      if (s.state === 'disconnected' && s.detail && s.detail.stored && !this._verified[name]) {
        this._verified[name] = true;
        this.connect(name, {});
      } else {
        this.ensureList(name);
      }
    },
    async connect(name, params) {
      this.busy.connect = true;
      try {
        await api('POST', '/api/sources/' + name + '/connect', params || {});
        this.gateNote[name] = '';
        this.tokenInput = '';
        await this.refresh();                                    // a new credential: watchSources lists again
        this.ensureList(name);
      } catch (e) {
        this.gateNote[name] = e.code === 'unknown_source'
          ? 'This source is not wired up in this build yet.'
          : String(e.message || '').split('\n')[0] + (e.hint ? ' ' + e.hint : '');   // the first line; the steps are on screen already
        await this.refresh();                                    // the state may have flipped to expired
      }
      this.busy.connect = false;
    },
    saveToken(name) {
      if (!this.tokenInput.trim()) return;
      this.connect(name, { token: this.tokenInput });
    },
    listOf(name) {
      if (!this.lists[name]) this.lists[name] = { items: [], folders: [], crumbs: [], path: null, next: null, loaded: false, loading: false, error: '' };
      return this.lists[name];
    },
    listVisible(name) {
      if (this.connecting(name)) return false;                   // the gate shows the code, whatever was listed before
      if (this.disconnecting === name) return false;             // Disconnect is under way: the gate says so
      const l = this.lists[name];
      return this.connected(name) || !!(l && l.loaded);          // an expired token keeps the last list on screen
    },
    // the new folder replaces path, items, folders and crumbs only once it answered: a failed open
    // (an expired sign-in, a dropped connection) leaves the last list and crumbs on screen
    openFolder(name, id) {
      this.chooser = null;
      return this.loadList(name, false, id || null);
    },
    ensureList(name) {
      const l = this.lists[name];
      const s = this.source(name);
      const listed = !!s && !!s.detail && s.detail.picks > 0;   // pasted links list without a sign-in, or with an expired one
      if (!(this.connected(name) || listed) || (l && (l.loaded || l.loading))) return;
      this.loadList(name);
    },
    // path: the folder to open (openFolder); left out, the list's own folder is fetched again
    async loadList(name, more, path) {
      const l = this.listOf(name);
      if (l.loading) return;
      l.loading = true;
      l.error = '';
      const target = path === undefined ? l.path : path;
      try {
        const q = [];
        if (target) q.push('path=' + encodeURIComponent(target));
        if (more && l.next) q.push('page=' + encodeURIComponent(l.next));
        const d = await api('GET', '/api/sources/' + name + '/list' + (q.length ? '?' + q.join('&') : ''));
        if (this.lists[name] !== l) return;                      // disconnected meanwhile: the answer is for a list that is gone
        l.path = target;
        l.items = more ? l.items.concat(d.items || []) : (d.items || []);
        // later pages may bring folders too (Nextcloud sends them all on the first): append, once per id
        const seen = new Set(more ? l.folders.map(f => f.id) : []);
        const folders = (d.folders || []).filter(f => !seen.has(f.id) && seen.add(f.id));
        l.folders = more ? l.folders.concat(folders) : folders;
        l.crumbs = d.crumbs || [];
        l.next = d.next || null;
        l.loaded = true;
      } catch (e) {
        if (this.lists[name] !== l) return;
        l.error = e.message;
        if (AUTH_CODES.includes(e.code)) await this.refresh();   // the gate or banner takes over
      } finally {
        l.loading = false;
      }
    },
    items(name) {
      const l = this.lists[name];
      return (l && l.items) || [];
    },
    emptyText(name) {
      if (name === 'gphotos') return this.filter === 'all' ? 'Nothing picked yet. Pick in Google Photos, or paste a share link below.' : 'Nothing of that kind picked yet.';
      return 'Nothing castable here.';
    },

    // ------------------------------------------------------------ Google Photos: the pick
    pickState() {
      const s = this.source('gphotos');
      return (s && s.detail && s.detail.pick) || null;
    },
    pickWaiting() {
      const p = this.pickState();
      return !!p && p.state === 'waiting';
    },
    // the server's picks_seq moves when a pick lands, a session drops or a link is added: fetch the list again
    watchPicks(s) {
      const g = s.sources && s.sources.gphotos;
      const seq = g && g.detail && typeof g.detail.picks_seq === 'number' ? g.detail.picks_seq : null;
      if (seq === null) return;
      if (this._picksSeq !== null && seq !== this._picksSeq && this.lists.gphotos) this.lists.gphotos.loaded = false;
      this._picksSeq = seq;
      const p = g.detail.pick;
      if (p && p.state === 'timeout') this.pickNote = 'The picker timed out before anything was picked. Pick again when you are ready.';
      else if (p && p.state === 'error' && p.error) this.pickNote = String(p.error.message || '').split('\n')[0] + (p.error.hint ? ' ' + p.error.hint : '');
      else this.pickNote = '';
    },
    async startPick() {
      this.busy.connect = true;
      try {
        await api('POST', '/api/sources/gphotos/pick', {});
        this.pickNote = '';
        await this.refresh();
      } catch (e) {
        this.pickNote = String(e.message || '').split('\n')[0] + (e.hint ? ' ' + e.hint : '');
        await this.refresh();                                    // a 401 flips the tab to expired
      }
      this.busy.connect = false;
    },
    async cancelPick() {
      try {
        await api('POST', '/api/sources/gphotos/pick', { cancel: true });
        await this.refresh();
      } catch (e) { this.flash(e.message); }
    },
    async addLink() {
      const link = this.linkInput.trim();
      if (!link) return;
      this.busy.connect = true;
      try {
        await api('POST', '/api/sources/gphotos/link', { link });
        this.linkInput = '';
        this.linkNote = '';
        if (this.lists.gphotos) this.lists.gphotos.loaded = false;
        await this.refresh();
      } catch (e) {
        this.linkNote = String(e.message || '').split('\n')[0] + (e.hint ? ' ' + e.hint : '');
      }
      this.busy.connect = false;
    },
    // ------------------------------------------------------------ Folders: the owner's folders on this computer
    // the form (Choose folder…, a typed path) sits on the gate and above the root tiles, never inside a folder
    folderBar(name) {
      if (name !== 'folders' || !this.connected(name)) return false;
      const l = this.lists[name];
      return !l || !l.path;
    },
    rootInfo(id) {
      const s = this.source('folders');
      const roots = (s && s.detail && s.detail.roots) || [];
      return roots.find(r => r.id === id) || null;
    },
    // the top level of the Folders tab lists the added folders: each has Remove
    atRoots(name) { return name === 'folders' && this.folderBar(name); },
    rootMissing(id) { const r = this.rootInfo(id); return !!r && !!r.missing; },
    async afterFolderChange() {
      await this.refresh();
      if (this.connected('folders')) await this.loadList('folders', false, null);
    },
    async addFolder() {
      const path = this.folderInput.trim();
      if (!path || this.busy.folder) return;
      this.busy.folder = true;
      this.folderNote = '';
      try {
        await api('POST', '/api/sources/folders/connect', { path });
        this.folderInput = '';
        await this.afterFolderChange();
      } catch (e) {
        this.folderNote = String(e.message || '').split('\n')[0] + (e.hint ? ' ' + e.hint : '');
      }
      this.busy.folder = false;
    },
    async chooseFolder() {
      if (this.busy.folder) return;
      this.busy.folder = true;
      this.folderNote = '';
      try {
        const d = await api('POST', '/api/sources/folders/choose');
        if (d && d.added) await this.afterFolderChange();          // cancelled: nothing changes
      } catch (e) {
        this.folderNote = String(e.message || '').split('\n')[0] + (e.hint ? ' ' + e.hint : '');
      }
      this.busy.folder = false;
    },
    // Remove asks once in place (no browser dialog): the first click arms it, the second removes
    async removeFolder(id) {
      if (this.confirmRemove !== id) { this.confirmRemove = id; return; }
      this.confirmRemove = '';
      try {
        await api('POST', '/api/sources/folders/remove', { root: id });
        await this.afterFolderChange();
      } catch (e) { this.flash(String(e.message || '').split('\n')[0]); }
    },
    // the header's Disconnect: on Folders it reads "Remove all folders" and asks once in place too
    disconnectLabel(name) {
      if (name !== 'folders') return 'Disconnect';
      return this.confirmRemove === '*' ? 'Remove all folders?' : 'Remove all folders';
    },
    disconnectClick(name) {
      if (name === 'folders' && this.confirmRemove !== '*') { this.confirmRemove = '*'; return; }
      this.disconnect(name);
    },
    visible(list) {
      if (this.filter === 'all') return list;
      return list.filter(it => it.kind === this.filter);
    },

    // ------------------------------------------------------------ selection
    key(it) { return it.source + ':' + it.id; },
    isSelected(it) { return this.selection.some(s => this.key(s) === this.key(it)); },
    toggle(it) {
      const k = this.key(it);
      const i = this.selection.findIndex(s => this.key(s) === k);
      if (i >= 0) this.selection.splice(i, 1);
      else this.selection.push({ source: it.source, id: it.id, name: it.name, kind: it.kind });
    },
    clearSelection() { this.selection = []; },
    // Select all (s20): the tiles the open folder shows now, loaded so far and after the filter; never
    // a page that is not loaded yet. One assignment, so 200 tiles render once.
    shownAllSelected(name) {
      const shown = this.visible(this.items(name));
      if (!shown.length) return false;
      const picked = new Set(this.selection.map(s => this.key(s)));
      return shown.every(it => picked.has(this.key(it)));
    },
    // appends what is not ticked yet, in on-screen order, after the earlier picks; when every shown
    // tile is ticked, unticks just those: picks from other tabs, folders or the filter stay
    selectAll(name) {
      const shown = this.visible(this.items(name));
      if (!shown.length) return;
      if (this.shownAllSelected(name)) {
        const keys = new Set(shown.map(it => this.key(it)));
        this.selection = this.selection.filter(s => !keys.has(this.key(s)));
        return;
      }
      const picked = new Set(this.selection.map(s => this.key(s)));
      const added = [];
      for (const it of shown) {
        const k = this.key(it);
        if (picked.has(k)) continue;
        picked.add(k);
        added.push({ source: it.source, id: it.id, name: it.name, kind: it.kind });
      }
      this.selection = this.selection.concat(added);
    },
    selectAllLabel(name) {
      const n = new Set(this.visible(this.items(name)).map(it => this.key(it))).size;   // each file once
      return (this.shownAllSelected(name) ? 'Deselect all (' : 'Select all (') + n + ')';
    },
    // the folder holds more than is loaded: exactly when Load more shows under the tiles
    moreToLoad(name) { return !!this.listOf(name).next && !this.expired(name); },

    // ------------------------------------------------------------ playback
    async castNow(it, quality) {
      if (it.variants && it.variants.length && !quality) {     // a heavy clip: the choice first
        this.chooser = this.chooser === this.key(it) ? null : this.key(it);
        return;
      }
      this.chooser = null;
      if (this.busy.cast) return;                 // a double tap sends one cast, not two
      this.busy.cast = true;
      try {
        const body = { source: it.source, id: it.id };
        if (quality) body.quality = quality;
        await api('POST', '/api/cast', body);
        this.dismissedCast = null;
        await this.refresh();
      } catch (e) { this.flash(e.message); }
      finally { this.busy.cast = false; }
    },
    async startShow() {
      if (!this.selection.length) return;
      this.busy.show = true;
      try {
        await api('POST', '/api/show', {
          items: this.selection.map(s => ({ source: s.source, id: s.id })),
          interval: this.interval,
        });
        this.selection = [];
        this.dismissedShowId = null;
        this.dismissedCast = null;
        await this.refresh();
      } catch (e) { this.flash(e.message); }
      this.busy.show = false;
    },
    // a show whose items came without ids (Folders, seen from the phone) can only be restarted on this computer
    canRestart() {
      const show = this.status.show;
      return !!show && !!show.items && show.items.length > 0 && show.items.every(it => it.id != null);
    },
    async restartShow() {
      const show = this.status.show;
      if (!this.canRestart()) return;
      try {
        await api('POST', '/api/show', {
          items: show.items.map(s => ({ source: s.source, id: s.id })),
          interval: this.interval,
        });
        this.dismissedShowId = null;
        await this.refresh();
      } catch (e) { this.flash(e.message); }
    },
    async showCtl(what) {
      try {
        const d = await api('POST', '/api/show/' + what);
        this.status.show = d.show;
      } catch (e) { this.flash(e.message); }
    },
    async stopAll() {
      this.busy.stop = true;
      try {
        await api('POST', '/api/stop');
        await this.refresh();
      } catch (e) { this.flash(e.message); }
      this.busy.stop = false;
    },
    async setInterval(v) {
      v = Math.round(Number(v));
      if (!(v >= 2 && v <= 600)) return;
      this.interval = v;
      try {
        const d = await api('POST', '/api/settings', { interval: v });
        this.status.settings = d.settings;
      } catch (e) { this.flash(e.message); }
    },

    // ------------------------------------------------------------ derived state
    castActive() {
      const c = this.status.cast;
      return !!c && ACTIVE.includes(c.state);
    },
    castFailed() {
      const c = this.status.cast;
      return !!c && c.state === 'failed' && !!c.error && this.dismissedCast !== c.generation;
    },
    castStateLabel() {
      const c = this.status.cast;
      if (!c) return '';
      if (c.state === 'preparing') {
        if (c.kind === 'photo') return 'converting…';
        return c.progress != null ? 'downloading ' + Math.round(c.progress * 100) + '%' : 'resolving…';
      }
      if (c.state === 'starting') return 'waiting for the TV…';
      if (c.state === 'paused') return 'paused';
      if (c.state === 'playing') return c.kind === 'photo' ? 'on screen' : 'playing';
      return c.state;
    },
    castTimes() {
      const c = this.status.cast;
      if (!c) return '';
      if (c.kind === 'photo') {
        const r = this.status.show && this.status.show.remaining;
        return r == null ? (c.state === 'playing' ? 'on screen' : this.castStateLabel()) : Math.ceil(r) + ' s';
      }
      return (c.position || '-') + ' / ' + (c.duration || '-');
    },
    castProgress() {
      const c = this.status.cast;
      if (!c) return 0;
      if (c.kind === 'photo') return this.showProgress();
      const p = toSec(c.position), d = toSec(c.duration);
      return d > 0 ? Math.min(100, 100 * p / d) : 0;
    },
    showActive() {
      const s = this.status.show;
      return !!s && (s.state === 'playing' || s.state === 'paused') && !this.showDismissed();
    },
    showDismissed() {
      const s = this.status.show;
      return !s || (this.dismissedShowId !== null && this.dismissedShowId === s.id) || s.state === 'cancelled' || s.state === 'stopped';
    },
    dismissShow() { if (this.status.show) this.dismissedShowId = this.status.show.id; },
    showPos() {
      const s = this.status.show;
      if (!s) return '';
      return (Math.max(0, s.index) + 1) + ' / ' + s.total;
    },
    showStateLabel() {
      const s = this.status.show;
      if (!s) return '';
      if (s.state === 'paused') return 'paused';
      if (s.state === 'playing') return s.skipped ? s.skipped + ' skipped' : 'running';
      return s.state;
    },
    showProgress() {
      const s = this.status.show;
      if (!s || s.remaining == null || !s.interval) return 0;
      return Math.max(0, Math.min(100, 100 * (1 - s.remaining / s.interval)));
    },
    nextLabel() {
      const s = this.status.show;
      if (!s) return '';
      if (s.state === 'paused') return 'Paused';
      if (!s.next) return 'Last item';
      if (s.current && s.current.kind === 'video') return 'Next after the video';
      if (s.remaining == null) return 'Next';
      return 'Next in ' + Math.ceil(s.remaining) + ' s';
    },
    idleLabel() {
      const tv = this.status.tv;
      if (!tv || !tv.ip) return 'No TV selected';
      if (tv.state === 'unreachable') return 'The TV is not answering';
      return window.matchMedia('(hover: none)').matches ? 'Tap a tile to cast it' : 'Nothing playing — TV ready';
    },
    togglePanel() {
      this.panel = !this.panel;
      if (this.panel) this.loadErrors();
    },
    // a browser tab on the computer running cast-tv is the only way to end it from the UI; the window
    // ends it by closing, and the phone may not end it at all (the server refuses it too)
    canQuit() { return !!this.status.host && !this.status.window && !this.ended; },
    async quitApp() {
      if (this.busy.quit) return;
      this.busy.quit = true;
      try {
        await api('POST', '/api/quit');
        this.ended = true;
        this.quitNote = 'cast-tv has ended; you can close this tab.';
      } catch (e) {
        this.quitNote = String(e.message || '').split('\n')[0] || 'cast-tv did not end.';
      }
      this.busy.quit = false;
    },
    // ------------------------------------------------------------ the menu entry
    // only on the computer running cast-tv, and only where it has a menu (status.shortcut is null elsewhere)
    menuVisible() { return !!this.status.host && !!this.status.shortcut && !this.ended; },
    menuLabel() {
      const s = this.status.shortcut || {};
      if (this.busy.menu) return 'Working…';
      if (!s.installed) return /\.lnk$/i.test(s.path || '') ? 'Add to Start menu' : 'Add to menu';
      if (!s.current) return 'Update menu entry (points to another file)';
      return 'Remove from menu';
    },
    async menuAction() {
      if (this.busy.menu) return;
      const s = this.status.shortcut || {};
      const action = s.installed && s.current ? 'remove' : 'install';
      const start = /\.lnk$/i.test(s.path || '');
      this.busy.menu = true;
      try {
        const d = await api('POST', '/api/shortcut', { action });
        this.status = Object.assign({}, this.status, { shortcut: d });
        this.menuNote = action === 'remove'
          ? (start ? 'Removed from the Start menu.' : 'Removed from the menu.')
          : (start ? 'Added: find cast-tv in Start.' : 'Added: find cast-tv in the applications menu.');
      } catch (e) {
        this.menuNote = String(e.message || '').split('\n')[0] || 'The menu entry could not be changed.';
      }
      this.busy.menu = false;
    },
    // ------------------------------------------------------------ the phone
    // only on the computer running cast-tv: the console used to be the one place these addresses were
    phoneVisible() { return !!this.status.host; },
    // every LAN address in the server's order (the default route first), without this machine's own
    phoneAddresses() { return (this.status.addresses || []).filter(a => !isLoopback(a)); },
    toggleQr(address) { this.qrOpen = this.qrOpen === address ? '' : address; },
    // the QR code as one path of 1x1 cells with a 4-cell quiet zone; null where qrcode.js is not loaded
    qrSvg(address) {
      if (this._qr[address]) return this._qr[address];
      if (typeof qrcode !== 'function') return null;
      const qr = qrcode(0, 'M');
      qr.addData(address);
      qr.make();
      const n = qr.getModuleCount(), q = 4;
      let d = '';
      for (let r = 0; r < n; r++) {
        for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += 'M' + (c + q) + ' ' + (r + q) + 'h1v1h-1z';
      }
      this._qr[address] = { size: n + 2 * q, d };
      return this._qr[address];
    },
    // the managed laptop's block-all policy, from the server's background question: say it before a cast fails
    firewallBlocked() { return !!this.status.firewall_blocked; },

    cardClass(e) {
      if (['tv_fetched_nothing', 'tv_unreachable', 'tv_rejected', 'tv_never_started', 'no_tv'].includes(e.code)) return 'bad';
      if (['dts_audio', 'token_rejected', 'no_token', 'refresh_rejected', 'graph_unauthorized', 'expired_token', 'nextcloud_unauthorized', 'revoke_failed',
           'authorization_declined', 'bad_verification_code', 'no_client_id', 'picker_unauthorized',
           'consent_timeout', 'consent_declined', 'no_google_client', 'repick_needed',
           'no_browser', 'browser_failed', 'browser_closed', 'browser_timeout', 'window_unavailable'].includes(e.code)) return 'warn';
      return '';
    },

    // ------------------------------------------------------------ helpers
    metaOf(it) {
      const parts = [];
      if (it.width && it.height) parts.push(it.width + ' × ' + it.height);
      if (it.size) parts.push(fmtSize(it.size));
      if (it.duration) parts.push(fmtDur(it.duration));
      if (!parts.length && it.mime) parts.push(it.mime);
      if (it.source === 'nextcloud' && it.date) parts.push(it.date);   // the server's last-modified date (metaTitle)
      return parts.join(' · ');
    },
    metaTitle(it) { return it.source === 'nextcloud' && it.date ? 'last modified' : ''; },
    fmtDur(sec) { return fmtDur(sec); },
    fmtTime(t) {
      if (!t) return '';
      const d = new Date(t * 1000);
      return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    },
    // a tile image that failed to load hides, that one image element only: a tile made again (the
    // folder opened again) tries its picture again; the same tile given a new URL (a film's frame asked
    // again after a timeout: &r=) shows and loads it (x-effect="thumbRetry($el, it.thumb)")
    thumbFailed(el, url) {
      el.hidden = true;
      el.dataset.failed = url || '';
    },
    thumbRetry(el, url) {
      if (el.hidden && (url || '') !== el.dataset.failed) el.hidden = false;
    },
    hueOf(name) {
      let h = 0;
      for (const ch of String(name || '')) h = (h * 31 + ch.charCodeAt(0)) % 360;
      return h;
    },
    flash(msg) {
      this.toast = msg || 'Something went wrong.';
      clearTimeout(this._toastTimer);
      this._toastTimer = setTimeout(() => { this.toast = ''; }, 5000);
    },
    // execCommand first, inside the click: in the cast-tv window (Qt WebEngine) navigator.clipboard
    // waits for a permission nobody is asked for, and its promise never settles
    async copy(text, what) {
      if (copyByCommand(text)) { this.flash('Copied.'); return; }
      try {
        await navigator.clipboard.writeText(text);
        this.flash('Copied.');
      } catch (e) {
        window.prompt('Copy this ' + (what || 'command') + ':', text);
      }
    },
  };
}

function copyByCommand(text) {
  const t = document.createElement('textarea');
  t.value = text;
  t.setAttribute('readonly', '');
  t.style.position = 'fixed';
  t.style.opacity = '0';
  document.body.appendChild(t);
  t.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  t.remove();
  return ok;
}

function isLoopback(address) {
  let host;
  try { host = new URL(address).hostname; } catch (e) { return false; }
  return host === 'localhost' || host === '[::1]' || /^127\./.test(host);
}

function fmtSize(n) {
  if (!n) return '';
  const units = ['B', 'KB', 'MB', 'GB'];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return (i >= 2 ? n.toFixed(1) : Math.round(n)) + ' ' + units[i];
}

function fmtDur(sec) {
  if (!sec && sec !== 0) return '';
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const mm = h ? String(m).padStart(2, '0') : String(m);
  return (h ? h + ':' : '') + mm + ':' + String(s).padStart(2, '0');
}

function toSec(text) {
  if (!text) return 0;
  const parts = String(text).split(':').map(Number);
  if (parts.some(isNaN)) return 0;
  return parts.reduce((acc, v) => acc * 60 + v, 0);
}

document.addEventListener('alpine:init', () => {
  Alpine.data('castTv', castTv);
});
