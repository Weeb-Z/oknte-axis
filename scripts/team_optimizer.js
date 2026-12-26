/**
 * oknte-axis: 异环·战力云 (ntetools.com/dps) 同源离线自动配队计算器 (严格单主C对齐网页端版)
 *
 * 数据分离:
 *   - 引擎与上游角色/弧盘数据读取自 data/upstream/ntetools_dps.html (由 sync_ntetools.py 刷新)
 *   - 个人角色箱子与觉醒默认读取自 data/custom/user_roster.json (永不被上游覆盖)
 *
 * 严格对齐网页端规则:
 *   1. 每队严格只允许 1 名使用「主力输出」模板的角色 (绝不把仅有主C模板的薄荷/白藏/海月塞入副C槽!)
 *   2. autoTeamScore() 直接输出与网页端右上角一致的「队伍 DPS」
 *   3. 支持网页端「适用倾陷伤害(估算)」开关 (默认开启，--no-tilt 关闭)
 *   4. 同时输出网页原生 autoTeamComposeABCAsync 结果、全带生存3队解、以及锁定现有队后的剩余最优补队
 *
 * 用法:
 *   node scripts/team_optimizer.js [--roster data/custom/user_roster.json] [--lock 娜娜莉,零,九原,浔,残虹,达芙蒂尔,早雾,阿德勒] [--no-tilt] [--top 10]
 */

const fs = require('fs');
const vm = require('vm');
const path = require('path');

const REPO_ROOT = path.resolve(__dirname, '..');
const HTML_PATH = path.join(REPO_ROOT, 'data', 'upstream', 'ntetools_dps.html');
const DEFAULT_ROSTER = path.join(REPO_ROOT, 'data', 'custom', 'user_roster.json');

function parseArgs(argv) {
  const out = { roster: DEFAULT_ROSTER, lock: [], top: 10, useTilt: true };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--roster' && argv[i + 1]) out.roster = argv[++i];
    else if (argv[i] === '--lock' && argv[i + 1]) out.lock = argv[++i].split(/[,，]/).map(s => s.trim()).filter(Boolean);
    else if (argv[i] === '--top' && argv[i + 1]) out.top = parseInt(argv[++i], 10) || 10;
    else if (argv[i] === '--no-tilt') out.useTilt = false;
  }
  return out;
}

function bootEngine(useTilt) {
  if (!fs.existsSync(HTML_PATH)) {
    console.error('缺少上游镜像: ' + HTML_PATH + '，请先运行 python scripts/sync_ntetools.py');
    process.exit(1);
  }
  const html = fs.readFileSync(HTML_PATH, 'utf8');
  const scripts = [];
  const re = /<script([^>]*)>([\s\S]*?)<\/script>/g;
  let m;
  while ((m = re.exec(html)) !== null) {
    const attrs = m[1];
    const idM = attrs.match(/id=["']([^"']+)["']/);
    const typeM = attrs.match(/type=["']([^"']+)["']/);
    scripts.push({ id: idM ? idM[1] : '', type: typeM ? typeM[1] : '', body: m[2] });
  }
  const storage = new Map();
  const jsonScripts = new Map();
  for (const s of scripts) if (s.type === 'application/json' && s.id) jsonScripts.set(s.id, s.body);
  const elemCache = new Map();
  function makeElem(tag = 'div', id = '') {
    return {
      tagName: tag.toUpperCase(), id, value: '',
      checked: useTilt && id.toLowerCase().includes('tilt'),
      disabled: false, innerHTML: '', textContent: jsonScripts.get(id) || '',
      className: '', style: {}, dataset: {}, children: [],
      classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
      addEventListener() {}, removeEventListener() {}, appendChild(c) { return c; }, removeChild() {},
      insertBefore() {}, remove() {}, querySelector() { return null; }, querySelectorAll() { return []; },
      getAttribute() { return null; }, setAttribute() {}, closest() { return null; }, focus() {}, blur() {}, click() {},
      getBoundingClientRect() { return { left: 0, top: 0, width: 100, height: 30 }; },
    };
  }
  const getEl = id => { if (!elemCache.has(id)) elemCache.set(id, makeElem('div', id)); return elemCache.get(id); };
  const sandbox = {
    console, Math, Date, JSON, Object, Array, Map, Set, WeakMap, WeakSet, Number, String, Boolean, RegExp, Error, TypeError, RangeError, Promise, Symbol, Reflect, Proxy,
    parseInt, parseFloat, isNaN, isFinite, encodeURIComponent, decodeURIComponent,
    setTimeout: (fn, ms) => setTimeout(fn, Math.min(ms || 0, 5)), clearTimeout, setInterval: () => 0, clearInterval: () => {},
    requestAnimationFrame: fn => setTimeout(fn, 1), cancelAnimationFrame: () => {}, structuredClone,
    performance: { now: () => Date.now() },
    localStorage: { getItem: k => storage.has(k) ? storage.get(k) : null, setItem: (k, v) => storage.set(k, String(v)), removeItem: k => storage.delete(k), clear: () => storage.clear() },
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {}, clear() {} },
    navigator: { userAgent: 'node', clipboard: { writeText: async () => {} } },
    location: { href: 'https://www.ntetools.com/dps/', search: '', hash: '', pathname: '/dps/' },
    history: { replaceState() {}, pushState() {} },
    addEventListener() {}, removeEventListener() {}, dispatchEvent() {}, alert() {}, confirm: () => true, prompt: () => null,
    matchMedia: () => ({ matches: false, addEventListener() {} }), getComputedStyle: () => ({}),
    CustomEvent: class { constructor(t, d) { this.type = t; this.detail = d?.detail; } },
    Event: class { constructor(t) { this.type = t; } },
    MutationObserver: class { observe() {} disconnect() {} }, ResizeObserver: class { observe() {} disconnect() {} }, IntersectionObserver: class { observe() {} disconnect() {} },
    fetch: async () => ({ ok: false, json: async () => ({}), text: async () => '' }),
    document: {
      getElementById: id => getEl(id), querySelector: () => makeElem('div'), querySelectorAll: () => [],
      createElement: tag => makeElem(tag), createTextNode: t => ({ textContent: t }), createDocumentFragment: () => makeElem('frag'),
      body: makeElem('body'), head: makeElem('head'), documentElement: makeElem('html'), addEventListener() {}, removeEventListener() {}, readyState: 'complete',
    },
  };
  sandbox.window = sandbox; sandbox.self = sandbox; sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  for (const sid of ['base316', 'arc316', 'custom-data', 'arc-edits', 'analysis302', 'core316']) {
    const sc = scripts.find(x => x.id === sid);
    if (sc) vm.runInContext(sc.body, sandbox, { filename: sid + '.js' });
  }
  return sandbox;
}

const args = parseArgs(process.argv);
const userRoster = JSON.parse(fs.readFileSync(args.roster, 'utf8'));
const sandbox = bootEngine(args.useTilt);

vm.runInContext(`(async () => {
  const allChars = CHARACTERS;
  const userRoster = ${JSON.stringify(userRoster)};
  const lockNames = new Set(${JSON.stringify(args.lock)});
  const topN = ${args.top};
  const SURV_NAMES = new Set(['阿德勒', '法帝娅', '埃德嘉', '伊洛伊']);

  const ownedMap = {}, awkMap = {};
  for (const ch of allChars) {
    ownedMap[ch.id] = Object.prototype.hasOwnProperty.call(userRoster, ch.name);
    awkMap[ch.id] = ownedMap[ch.id] ? userRoster[ch.name] : 0;
  }
  localStorage.setItem('yihuan_char_own_v1', JSON.stringify(ownedMap));
  localStorage.setItem('yihuan_char_awk_v1', JSON.stringify(awkMap));
  Object.assign(CHAR_OWN, ownedMap);
  Object.assign(CHAR_AWK, awkMap);
  window.__ALLOW_UNOWNED_ARC = true;
  profiles.push(...defaultProfilesList());
  autoTeamScoreReset();

  const ownedIds = allChars.filter(c => ownedMap[c.id]).map(c => c.id);
  const idToName = Object.fromEntries(allChars.map(c => [c.id, c.name]));
  const idToEl = Object.fromEntries(allChars.map(c => [c.id, c.element]));

  // 严格区分「主力输出模板」与「非主C(副C/辅助/生存)模板」— 与网页端 autoTeamCandidateOk 100% 一致!
  const mainProf = {}, subProf = {};
  for (const p of profiles) {
    const cid = p.state?.base?.charId;
    if (!ownedMap[cid]) continue;
    if (p.state?.base?.role === '主力输出') mainProf[cid] = p;
    else subProf[cid] = p;
  }

  function makeStrictSlots(mainCid, auxCids) {
    const mp = mainProf[mainCid];
    if (!mp) return null;
    const slots = [{ charId: mainCid, profileId: mp.id }];
    for (const cid of auxCids) {
      const sp = subProf[cid]; // 绝不允许把仅有主C模板的角色塞进副C位!
      if (!sp) return null;
      slots.push({ charId: cid, profileId: sp.id });
    }
    return slots;
  }
  const fmtTeam = cids => cids.map(c => idToName[c] + '(' + awkMap[c] + '觉/' + idToEl[c] + ')').join(' + ');

  // 1) 网页端原生 3 队优化算法
  console.log('=== 1. 网页端原生 autoTeamComposeABCAsync (严格单主C · 全弧盘假设) ===');
  const resABC = await autoTeamComposeABCAsync([], () => {});
  if (resABC) {
    let sum = 0;
    for (const [label, arr] of [['A队', resABC.a], ['B队', resABC.b], ['C队', resABC.c]]) {
      const dps = arr ? autoTeamScore(arr, true) : 0;
      sum += dps;
      const desc = (arr || []).filter(Boolean).map(t => {
        const p = profileById(t.profileId);
        return idToName[t.charId] + '(' + awkMap[t.charId] + '觉/' + (p?.state?.base?.role || '') + ')';
      }).join(' + ');
      console.log('  ' + label + ': DPS=' + dps.toFixed(2).padStart(10) + ' | ' + desc);
    }
    console.log('  三队合计 DPS: ' + sum.toFixed(2));
  }

  // 2) 各主C 严格单主C 最优配队 (极限 vs 带生存)
  console.log('\\n=== 2. 各主C 严格单主C 最优配队 (仅允许具备副C/辅助模板的角色入副位) ===');
  const mainIds = ownedIds.filter(id => mainProf[id]);
  const subEligible = ownedIds.filter(id => subProf[id]);
  const survPool = [], anyPool = [];
  for (const mainCid of mainIds) {
    const others = subEligible.filter(x => x !== mainCid);
    const list = [];
    for (let i = 0; i < others.length; i++) {
      for (let j = i + 1; j < others.length; j++) {
        for (let k = j + 1; k < others.length; k++) {
          const aux = [others[i], others[j], others[k]];
          const slots = makeStrictSlots(mainCid, aux);
          if (!slots) continue;
          const dps = autoTeamScore(slots, true);
          const hasSurv = [mainCid, ...aux].some(c => SURV_NAMES.has(idToName[c]));
          list.push({ cids: [mainCid, ...aux], dps, hasSurv });
        }
      }
    }
    list.sort((a, b) => b.dps - a.dps);
    if (!list.length) continue;
    const topAny = list[0];
    const topSurv = list.find(x => x.hasSurv);
    console.log(
      '  [' + idToName[mainCid] + '(' + awkMap[mainCid] + '觉)] 极限=' + Math.round(topAny.dps).toString().padStart(6) +
      ' (' + fmtTeam(topAny.cids) + ') | 带生存=' +
      (topSurv ? Math.round(topSurv.dps).toString().padStart(6) + ' (' + fmtTeam(topSurv.cids) + ')' : '无')
    );
    anyPool.push(...list.slice(0, 15));
    survPool.push(...list.filter(x => x.hasSurv).slice(0, 15));
  }

  // 3) 3队全带生存位最优解 (严格单主C)
  survPool.sort((a, b) => b.dps - a.dps);
  let best3Surv = { sum: 0, teams: null };
  const sp = survPool.slice(0, 70);
  for (let i = 0; i < sp.length; i++) {
    const a = sp[i], sA = new Set(a.cids);
    for (let j = i + 1; j < sp.length; j++) {
      const b = sp[j];
      if (b.cids.some(x => sA.has(x))) continue;
      const sAB = new Set([...sA, ...b.cids]);
      for (let k = j + 1; k < sp.length; k++) {
        const c = sp[k];
        if (c.cids.some(x => sAB.has(x))) continue;
        const sum = a.dps + b.dps + c.dps;
        if (sum > best3Surv.sum) best3Surv = { sum, teams: [a, b, c] };
      }
    }
  }
  console.log('\\n=== 3. 3队全带生存位最优解 (严格单主C, 合计 DPS=' + Math.round(best3Surv.sum) + ') ===');
  if (best3Surv.teams) {
    best3Surv.teams.slice().sort((a, b) => b.dps - a.dps).forEach((t, idx) => {
      console.log('  第' + (idx + 1) + '队: DPS=' + Math.round(t.dps).toString().padStart(6) + ' [带生存] | ' + fmtTeam(t.cids));
    });
  }

  // 4) 锁定已有队伍后，剩余角色的严格单主C Top 补队推荐
  if (lockNames.size > 0) {
    const remMains = mainIds.filter(id => !lockNames.has(idToName[id]));
    const remSubs = subEligible.filter(id => !lockNames.has(idToName[id]));
    const remList = [];
    for (const mainCid of remMains) {
      const others = remSubs.filter(x => x !== mainCid);
      for (let i = 0; i < others.length; i++) {
        for (let j = i + 1; j < others.length; j++) {
          for (let k = j + 1; k < others.length; k++) {
            const aux = [others[i], others[j], others[k]];
            const slots = makeStrictSlots(mainCid, aux);
            if (!slots) continue;
            const dps = autoTeamScore(slots, true);
            const hasSurv = [mainCid, ...aux].some(c => SURV_NAMES.has(idToName[c]));
            remList.push({ cids: [mainCid, ...aux], dps, hasSurv });
          }
        }
      }
    }
    remList.sort((a, b) => b.dps - a.dps);
    console.log('\\n=== 4. 锁定已有队伍后，剩余角色严格单主C Top ' + topN + ' 补队推荐 ===');
    remList.slice(0, topN).forEach((t, idx) => {
      console.log('  #' + (idx + 1) + ' DPS=' + Math.round(t.dps).toString().padStart(6) + (t.hasSurv ? ' [带生存] | ' : ' [无生存] | ') + fmtTeam(t.cids));
    });
  }
})();`, sandbox);
