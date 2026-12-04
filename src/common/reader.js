// 阅读器公共逻辑：设置项、存档读写
// 手环 9 Pro 只跑单页，这里的函数不做缓存，避免页面销毁后仍被全局引用

import storage from '@system.storage'

// 正文字号可无级调节。剧本里存的是**原始文本**，分页由 game.ux 在运行时按当前
// 字号现算（每行字数 = 正文框宽 / 字号），所以字号能随便调，不会出现折行。
export const SIZE_MIN = 14
export const SIZE_MAX = 28

// 打字机速度：每字毫秒，0 = 整句立即显示
export const SPEED_MIN = 0
export const SPEED_MAX = 120

// 自动播放：每字停留毫秒，0 = 关闭
export const AUTO_MIN = 0
export const AUTO_MAX = 200

export const DEFAULT_SETTINGS = {
  size: 18,       // 正文字号 px（212 宽的屏，9 个字一行）
  speed: 28,      // 打字机 每字毫秒
  autoMs: 0,      // 自动播放 每字停留毫秒（0 = 关）
  fast: false,    // 快速播放（瞬间出字 + 连播，遇到选项/结局自动停）
  keepOn: true,   // 阅读时屏幕常亮（走 @system.brightness）
  // 长按画面的行为：'hide' 隐藏界面 / 'fast' 按住快进 / 'off' 什么都不做
  // 默认 'off'：长按隐藏界面容易误触（阅读时手指搭在屏幕上就会触发），
  // 想要的玩家可以在设置里自己开。
  longpress: 'off'
}

export const MAX_SLOTS = 6

function clampInt(v, lo, hi, dflt) {
  const n = Math.round(Number(v))
  if (!isFinite(n)) return dflt
  return Math.max(lo, Math.min(hi, n))
}

export function normalizeSettings(raw) {
  const s = Object.assign({}, DEFAULT_SETTINGS, raw || {})
  s.size = clampInt(s.size, SIZE_MIN, SIZE_MAX, DEFAULT_SETTINGS.size)
  s.speed = clampInt(s.speed, SPEED_MIN, SPEED_MAX, DEFAULT_SETTINGS.speed)
  s.autoMs = clampInt(s.autoMs, AUTO_MIN, AUTO_MAX, DEFAULT_SETTINGS.autoMs)
  // fast 不持久化，读回来一律关（老存档里可能残留 true）
  s.fast = false
  // keepOn 默认是 true，所以不能用 !!s.keepOn ——
  // 老存档里没有这个键时会被压成 false，行为会跟默认不一致。
  s.keepOn = (s.keepOn === undefined || s.keepOn === null)
    ? DEFAULT_SETTINGS.keepOn : !!s.keepOn
  // longpress 现在是三选一的字符串，但要兼容两种老存档：
  //   true / false（2.4 的开关）、没有这个键
  if (s.longpress === true) s.longpress = 'hide'
  else if (s.longpress === false) s.longpress = 'off'
  else if (s.longpress !== 'hide' && s.longpress !== 'fast' && s.longpress !== 'off') {
    s.longpress = DEFAULT_SETTINGS.longpress
  }
  // 旧版本存的是 auto(bool) + autoSpeed 三档，这里直接丢掉、走默认
  delete s.auto
  delete s.autoSpeed
  return s
}

// 自动播放停留：基础 700ms + 每字 autoMs，夹在 1.2~12 秒
export function autoDelay(text, autoMs) {
  const n = String(text || '').replace(/\s/g, '').length
  return Math.max(1200, Math.min(12000, Math.round(700 + n * autoMs)))
}

// ---------------------------------------------------------------- 换行与分页
// 正文页和关于页共用这一套。之所以在运行时算而不是构建期切好，
// 是因为设置里字号可以无级调节，切好的行会随字号变化而失效。
// 断行优先落在标点之后，避免标点跑到行首。

const BREAK_AFTER = '，。！？；：、）」』…—'

export function wrapText(text, cpl) {
  const lines = []
  const raws = String(text || '').split('\n')
  for (let i = 0; i < raws.length; i++) {
    let s = raws[i]
    if (s === '') { lines.push(''); continue }
    while (s.length > cpl) {
      let cut = cpl
      const lo = Math.max(2, cpl - 8)
      for (let k = cpl; k > lo; k--) {
        if (BREAK_AFTER.indexOf(s.charAt(k - 1)) >= 0) { cut = k; break }
      }
      lines.push(s.slice(0, cut))
      s = s.slice(cut)
    }
    lines.push(s)
  }
  return lines.length ? lines : ['']
}

export function paginateText(text, cpl, lpp) {
  const lines = wrapText(text, cpl)
  const pages = []
  for (let i = 0; i < lines.length; i += lpp) pages.push(lines.slice(i, i + lpp))
  return pages.length ? pages : [['']]
}

// ---------------------------------------------------------------- storage

export function readJSON(key, fallback, done) {
  storage.get({
    key: key,
    default: '',
    success: (v) => {
      if (!v) return done(fallback)
      try {
        done(JSON.parse(v))
      } catch (e) {
        done(fallback)
      }
    },
    fail: () => done(fallback)
  })
}

export function writeJSON(key, value, done) {
  storage.set({
    key: key,
    value: JSON.stringify(value),
    success: () => { if (done) done(true) },
    fail: () => { if (done) done(false) }
  })
}

export function loadSettings(done) {
  readJSON('settings', null, (v) => done(normalizeSettings(v)))
}

export function saveSettings(s, done) {
  // ⚠️ `fast`（快进）**不持久化**。
  // 它是阅读时的临时状态、不是偏好设置 —— 存下来的话，
  // 退出时开着快进、下次进来会直接狂翻剧情（真机上反馈过）。
  const t = Object.assign({}, s)
  delete t.fast
  writeJSON('settings', t, done)
}

export function loadSaves(done) {
  readJSON('saves', [], (v) => done(Array.isArray(v) ? v : []))
}

export function saveSaves(list, done) {
  writeJSON('saves', list, done)
}

export function loadAutoSave(done) {
  readJSON('autoSave', null, done)
}

export function saveAutoSave(data, done) {
  writeJSON('autoSave', data, done)
}

// ---------------------------------------------------------------- CG 鉴赏解锁记录
// 存的是「看过的 CG 图片下标」数组，对应原作里的 renpy.seen_image(...)
export function loadSeen(done) {
  readJSON('cgSeen', [], (v) => done(Array.isArray(v) ? v : []))
}

export function saveSeen(list, done) {
  writeJSON('cgSeen', list, done)
}

// ---------------------------------------------------------------- 通关记录
// 只有真结局才算通关；后日谈是通关奖励，通关前不出现在章节选择里
// ---------------------------------------------------------------- 周目进度
// sui_x_complete / sum_complete / any_end 这些是**跨周目**的：原作靠它们
// 在二周目解锁穗-第七章与真结局。只写进当前存档的话，真结局永远走不到。
const PROGRESS_RE = /^(sui_\d+_complete|sui_complete|sum_complete|any_end|complete_end\d+)$/

export function loadProgress(done) {
  readJSON('progress', {}, (v) => done(v && typeof v === 'object' ? v : {}))
}

export function mergeProgress(flags, done) {
  readJSON('progress', {}, (old) => {
    const out = {}
    for (const k in old) out[k] = old[k]
    for (const k in flags) {
      if (!PROGRESS_RE.test(k)) continue
      const v = flags[k]
      const p = out[k]
      out[k] = (typeof v === 'number' && typeof p === 'number') ? Math.max(p, v) : v
    }
    writeJSON('progress', out, done)
  })
}

export function clearProgress(done) {
  writeJSON('progress', {}, done)
}

export function loadCleared(done) {
  readJSON('cleared', null, (v) => done(!!(v && v.ok)))
}

export function markCleared(done) {
  writeJSON('cleared', { ok: 1, at: Date.now() }, done)
}

// ---------------------------------------------------------------- 条件表达式
// 剧本里的条件形如 !sui_7_complete && sui_6_complete && sum_complete>=2，
// 变量只可能是 flags 里的键。写一个小解析器，避免用 eval（快应用里也不让用）。
export function evalExpr(src, flags) {
  const s = String(src === null || src === undefined ? '' : src)
  const f = flags || {}
  let i = 0
  function ws() { while (i < s.length && /\s/.test(s.charAt(i))) i++ }
  function peek(t) { ws(); return s.substr(i, t.length) === t }
  function eat(t) { if (peek(t)) { i += t.length; return true } return false }
  function num(v) { const n = Number(v); return isFinite(n) ? n : 0 }
  function looseEq(a, b) {
    if (typeof a === 'string' || typeof b === 'string') return String(a) === String(b)
    return num(a) === num(b)
  }
  function primary() {
    ws()
    if (eat('(')) { const v = or(); eat(')'); return v }
    if (eat('!')) return primary() ? 0 : 1
    if (eat('-')) return -num(primary())
    const c = s.charAt(i)
    if (c === '"' || c === "'") {
      const q = c
      i++
      let out = ''
      while (i < s.length && s.charAt(i) !== q) out += s.charAt(i++)
      i++
      return out
    }
    const m = /^\d+(\.\d+)?/.exec(s.slice(i))
    if (m) { i += m[0].length; return Number(m[0]) }
    const id = /^[A-Za-z_\u4e00-\u9fa5][\w\u4e00-\u9fa5]*/.exec(s.slice(i))
    if (id) {
      i += id[0].length
      const v = f[id[0]]
      return v === undefined || v === null ? 0 : v
    }
    i++
    return 0
  }
  function mul() {
    let v = primary()
    for (;;) {
      if (eat('*')) v = num(v) * num(primary())
      else if (eat('/')) { const d = num(primary()); v = d ? num(v) / d : 0 }
      else return v
    }
  }
  function add() {
    let v = mul()
    for (;;) {
      if (eat('+')) v = num(v) + num(primary())
      else if (eat('-')) v = num(v) - num(primary())
      else return v
    }
  }
  function cmp() {
    const a = add()
    if (eat('>=')) return num(a) >= num(add()) ? 1 : 0
    if (eat('<=')) return num(a) <= num(add()) ? 1 : 0
    if (eat('==')) return looseEq(a, add()) ? 1 : 0
    if (eat('!=')) return looseEq(a, add()) ? 0 : 1
    if (eat('>')) return num(a) > num(add()) ? 1 : 0
    if (eat('<')) return num(a) < num(add()) ? 1 : 0
    return a
  }
  function and() {
    let v = cmp()
    for (;;) {
      if (eat('&&')) { const b = cmp(); v = (v && b) ? 1 : 0 } else return v
    }
  }
  function or() {
    let v = and()
    for (;;) {
      if (eat('||')) { const b = and(); v = (v || b) ? 1 : 0 } else return v
    }
  }
  try { return or() } catch (e) { return 0 }
}
