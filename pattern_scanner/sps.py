# Python port of the Swing Pattern Scanner (Pine v6) detection + breakout logic, default inputs.
import json, math, sys

leftBars, rightBars, atrLen = 5, 5, 14
tolMult, minHMult, minTouches, maxPatBars = 0.5, 2.0, 4, 300
brkBufMult, maxFormBars, maxTradeBars = 0.1, 60, 80
useVolF, volMult, trendMode, emaLen, minScore = True, 1.2, "Slim", 200, 50
dirMode = "Alleen bullish (long)"
brkLvlMode = "Neckline / trendlijn"
minRR, maxChase = 1.5, 1.5
QF = {'on': False, 'noFlag': True, 'maxEma50': 5.0, 'maxRsi': 62.0, 'maxChase': 0.45}
poleMult, maxPoleBars, maxFlagBars, maxFlagRetr, cupMinBars, handleRetr = 3.0, 20, 25, 0.5, 35, 0.5
formMode, showFailed, maxDrawn = "Actueel", True, 40
goalPct, rtMargin, goalBars = 10.0, 0.25, 120
N_PAT, MAX_PIV, BUF_MAX = 18, 30, 1000
(ID_DT, ID_DB, ID_TT, ID_TB, ID_HS, ID_IHS, ID_RW, ID_FW, ID_AT, ID_DTR, ID_ST,
 ID_BUF, ID_BEF, ID_BUP, ID_BEP, ID_RECT, ID_CUP, ID_ICUP) = range(18)
PAT_NAMES = ["Double Top", "Double Bottom", "Triple Top", "Triple Bottom", "Head & Shoulders", "Inverse H&S",
             "Rising Wedge", "Falling Wedge", "Ascending Triangle", "Descending Triangle", "Symmetrical Triangle",
             "Bull Flag", "Bear Flag", "Bullish Pennant", "Bearish Pennant", "Rectangle", "Cup & Handle",
             "Inverse Cup & Handle"]
na = None


def isna(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def pround(x):
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


class Pivot:
    def __init__(s, price, idx, d):
        s.price, s.idx, s.dir = price, idx, d


class TLine:
    def __init__(s, x1=0, y1=na, slope=0.0, touches=0, resid=0.0, ok=False):
        s.x1, s.y1, s.slope, s.touches, s.resid, s.ok = x1, y1, slope, touches, resid, ok


class TLGeo:
    def __init__(s):
        s.ok = False; s.up = None; s.lo = None; s.startIdx = 0; s.endIdx = 0; s.dU = 0.0; s.dL = 0.0
        s.wStart = 0.0; s.wEnd = 0.0; s.touches = 0; s.fit = 0.0; s.lastHigh = na; s.lastLow = na


class Pattern:
    def __init__(s, pid, d, startIdx, lastIdx, touches):
        s.pid, s.dir, s.startIdx, s.lastIdx, s.touches = pid, d, startIdx, lastIdx, touches
        s.status = 0; s.reason = ""; s.baseScore = 0.0; s.score = 0.0
        s.hasU = False; s.ux1 = 0; s.uy1 = 0.0; s.uSlope = 0.0
        s.hasL = False; s.lx1 = 0; s.ly1 = 0.0; s.lSlope = 0.0
        s.failOpp = False; s.height = 0.0; s.stopBull = na; s.stopBear = na; s.expireIdx = 0
        s.brkIdx = na; s.entry = na; s.tgt = na; s.stp = na; s.rr = na; s.gone = False
        s.topLvl = na; s.botLvl = na; s.regId = 0; s.rtLvl = na; s.retested = False; s.goalRes = 0
        s.goalBarsTo = na; s.stopBar = None; s.px = []; s.py = []; s.trig = na; s.lvl = na


def clamp01(v):
    return max(0.0, min(1.0, v))


def dirAllowed(d):
    return d == 0 or (d == 1 and dirMode != "Alleen bearish (short)") or (d == -1 and dirMode != "Alleen bullish (long)")


def isCont(pid):
    return pid >= ID_AT


def lineVal(x1, y1, slope, x):
    return y1 + slope * (x - x1)


def run(dates, O, H, L, C, V, sym=""):
    n = len(C)
    # --- indicators ---
    atr = [na] * n; tr = []
    for i in range(n):
        t = H[i] - L[i] if i == 0 else max(H[i] - L[i], abs(H[i] - C[i - 1]), abs(L[i] - C[i - 1]))
        tr.append(t)
        if i == atrLen - 1:
            atr[i] = sum(tr[:atrLen]) / atrLen
        elif i >= atrLen:
            atr[i] = (atr[i - 1] * (atrLen - 1) + t) / atrLen
    volSma = [na] * n
    for i in range(19, n):
        w = V[i - 19:i + 1]
        volSma[i] = sum(w) / 20.0
    ema50 = [na] * n; a50 = 2.0 / 51
    for i in range(n):
        if i == 49: ema50[i] = sum(C[:50]) / 50
        elif i >= 50: ema50[i] = a50 * C[i] + (1 - a50) * ema50[i - 1]
    rsiv = [na] * n; ag = al = 0.0
    for i in range(1, n):
        ch = C[i] - C[i - 1]; up = max(ch, 0.0); dn = max(-ch, 0.0)
        if i <= 14: ag += up / 14; al += dn / 14
        else: ag = (ag * 13 + up) / 14; al = (al * 13 + dn) / 14
        if i >= 14: rsiv[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    ema = [na] * n
    a = 2.0 / (emaLen + 1)
    for i in range(n):
        if i == emaLen - 1:
            ema[i] = sum(C[:emaLen]) / emaLen
        elif i >= emaLen:
            ema[i] = a * C[i] + (1 - a) * ema[i - 1]

    def pivhigh(i):
        c = i - rightBars
        if c - leftBars < 0: return na
        v = H[c]
        for k in range(c - leftBars, c):
            if H[k] >= v: return na
        for k in range(c + 1, i + 1):
            if H[k] > v: return na
        return v

    def pivlow(i):
        c = i - rightBars
        if c - leftBars < 0: return na
        v = L[c]
        for k in range(c - leftBars, c):
            if L[k] <= v: return na
        for k in range(c + 1, i + 1):
            if L[k] < v: return na
        return v

    zz = []; pats = []; regCounter = [0]; events = []
    st = {"brk": 0, "dir": 0, "aft": 0, "no": 0}
    S = {}  # per-bar state

    def zzAt(k):
        return zz[len(zz) - 1 - k]

    def closeAt(b):
        off = S['bar'] - b
        if 0 <= off < min(BUF_MAX, S['bar'] + 1):
            return C[b]
        return na

    def isClean(x1, y1, slope, fromX, toX, side, tol):
        if toX - fromX > BUF_MAX - 2: return False
        if fromX <= toX:
            for b in range(fromX, toX + 1):
                c = closeAt(b)
                if isna(c): return False
                v = lineVal(x1, y1, slope, b)
                if side == 1 and c > v + tol: return False
                if side == -1 and c < v - tol: return False
        return True

    def touchPts(t): return 25.0 * clamp01((t - 2) / 4.0)

    def durPts(ln, lo, hi):
        r = 20.0
        if ln < lo: r = 20.0 * ln / lo
        elif ln > hi: r = 20.0 * max(0.0, 1.0 - float(ln - hi) / hi)
        return r

    def newPattern(pid, d, startIdx, lastIdx, sym_, touches, dl, dh):
        p = Pattern(pid, d, startIdx, lastIdx, touches)
        p.baseScore = min(100.0, 35.0 * clamp01(sym_) + touchPts(touches) + durPts(lastIdx - startIdx, dl, dh))
        p.score = p.baseScore
        p.expireIdx = lastIdx + maxFormBars
        return p

    def addPt(p, x, y): p.px.append(x); p.py.append(y)

    def setSideLine(p, side, x1, y1, slope):
        if side == 1: p.hasU, p.ux1, p.uy1, p.uSlope = True, x1, y1, slope
        else: p.hasL, p.lx1, p.ly1, p.lSlope = True, x1, y1, slope

    def setStopLvl(p, lvl):
        if p.dir == 1: p.stopBull = lvl
        else: p.stopBear = lvl

    def addZZPts(p, fromIdx):
        for pv in zz:
            if pv.idx >= fromIdx: addPt(p, pv.idx, pv.price)

    def sidePivots(d, nn):
        out = []; m = min(nn, len(zz))
        for k in range(m - 1, -1, -1):
            pv = zzAt(k)
            if pv.dir == d: out.append(pv)
        return out

    def fitLine(pts, tol):
        t = TLine(); nn = len(pts)
        if nn >= 3:
            A, B, Cc = pts[nn - 3], pts[nn - 2], pts[nn - 1]
            if Cc.idx > A.idx:
                sl = (Cc.price - A.price) / (Cc.idx - A.idx)
                r = abs(B.price - lineVal(A.idx, A.price, sl, B.idx))
                if r <= tol: t = TLine(A.idx, A.price, sl, 3, r, True)
        if not t.ok and nn >= 2:
            b2, c2 = pts[nn - 2], pts[nn - 1]
            if c2.idx > b2.idx: t = TLine(b2.idx, b2.price, (c2.price - b2.price) / (c2.idx - b2.idx), 2, 0.0, True)
        return t

    def analyzeTL():
        g = TLGeo(); atrVal = S['atr']
        if len(zz) >= 4:
            tol = atrVal * tolMult
            hs = sidePivots(1, 6); ls = sidePivots(-1, 6)
            if len(hs) >= 2 and len(ls) >= 2:
                u = fitLine(hs, tol); w = fitLine(ls, tol)
                if u.ok and w.ok:
                    stt = min(u.x1, w.x1); en = zzAt(0).idx; sp = en - stt
                    if 0 < sp <= maxPatBars:
                        ws = lineVal(u.x1, u.y1, u.slope, stt) - lineVal(w.x1, w.y1, w.slope, stt)
                        we = lineVal(u.x1, u.y1, u.slope, en) - lineVal(w.x1, w.y1, w.slope, en)
                        if ws > 0 and we > 0:
                            if isClean(u.x1, u.y1, u.slope, u.x1, en, 1, tol) and isClean(w.x1, w.y1, w.slope, w.x1, en, -1, tol):
                                g.ok = True; g.up = u; g.lo = w; g.startIdx = stt; g.endIdx = en
                                g.dU = u.slope * sp; g.dL = w.slope * sp; g.wStart = ws; g.wEnd = we
                                g.touches = u.touches + w.touches
                                g.fit = 1.0 - (u.resid + w.resid) / (2.0 * tol)
                                g.lastHigh = hs[-1].price; g.lastLow = ls[-1].price
        return g

    def makeTL(g, pid, d, converging):
        p = newPattern(pid, d, g.startIdx, g.endIdx, g.fit, g.touches, 15, 150)
        setSideLine(p, 1, g.up.x1, g.up.y1, g.up.slope)
        setSideLine(p, -1, g.lo.x1, g.lo.y1, g.lo.slope)
        p.height = g.wStart; p.failOpp = d != 0
        if d >= 0: p.stopBull = g.lastLow
        if d <= 0: p.stopBear = g.lastHigh
        conv = g.lo.slope - g.up.slope
        if converging and conv > 0:
            apexOff = g.wStart / conv
            if apexOff < 5000: p.expireIdx = min(p.expireIdx, g.startIdx + pround(apexOff))
        addZZPts(p, g.startIdx)
        return p

    def coreDouble(sg, pid):
        atrVal = S['atr']
        if len(zz) >= 4 and zzAt(0).dir == sg:
            tol = atrVal * tolMult
            e2, v, e1, v0 = zzAt(0), zzAt(1), zzAt(2), zzAt(3)
            q1, q2, qv, qv0 = sg * e1.price, sg * e2.price, sg * v.price, sg * v0.price
            diff = abs(q1 - q2); depth = min(q1, q2) - qv; ln = e2.idx - e1.idx
            if diff <= tol and depth >= minHMult * atrVal and qv0 < qv and 0 < ln <= maxPatBars:
                p = newPattern(pid, -sg, e1.idx, e2.idx, 1.0 - diff / tol, 3, 15, 150)
                setSideLine(p, -sg, e1.idx, v.price, 0.0)
                p.height = (q1 + q2) / 2.0 - qv
                setStopLvl(p, sg * max(q1, q2))
                for pv in (v0, e1, v, e2): addPt(p, pv.idx, pv.price)
                return p
        return None

    def coreTriple(sg, pid):
        atrVal = S['atr']; nn = len(zz)
        if nn >= 5 and zzAt(0).dir == sg:
            tol = atrVal * tolMult
            e3, v2, e2, v1, e1 = zzAt(0), zzAt(1), zzAt(2), zzAt(3), zzAt(4)
            q1, q2, q3 = sg * e1.price, sg * e2.price, sg * e3.price
            qv1, qv2 = sg * v1.price, sg * v2.price
            qMax, qMin = max(q1, q2, q3), min(q1, q2, q3); rng = qMax - qMin
            neckQ, innerQ = min(qv1, qv2), max(qv1, qv2)
            prior = nn < 6 or sg * zzAt(5).price < neckQ
            ln = e3.idx - e1.idx
            if rng <= tol and qMin - innerQ >= tol and qMin - neckQ >= minHMult * atrVal and prior and 0 < ln <= maxPatBars:
                p = newPattern(pid, -sg, e1.idx, e3.idx, 1.0 - rng / tol, 5, 20, 200)
                setSideLine(p, -sg, e1.idx, sg * neckQ, 0.0)
                p.height = (q1 + q2 + q3) / 3.0 - neckQ
                setStopLvl(p, sg * qMax)
                for pv in (e1, v1, e2, v2, e3): addPt(p, pv.idx, pv.price)
                return p
        return None

    def coreHS(sg, pid):
        atrVal = S['atr']; nn = len(zz)
        if nn >= 5 and zzAt(0).dir == sg:
            tol = atrVal * tolMult
            rs, v2, hd, v1, ls = zzAt(0), zzAt(1), zzAt(2), zzAt(3), zzAt(4)
            if v2.idx > v1.idx and hd.idx > ls.idx and rs.idx > hd.idx:
                qls, qhd, qrs = sg * ls.price, sg * hd.price, sg * rs.price
                qv1, qv2 = sg * v1.price, sg * v2.price
                slQ = (qv2 - qv1) / (v2.idx - v1.idx)
                nlLs = qv1 + slQ * (ls.idx - v1.idx); nlHd = qv1 + slQ * (hd.idx - v1.idx); nlRs = qv1 + slQ * (rs.idx - v1.idx)
                hQ = qhd - nlHd
                prior = nn < 6 or sg * zzAt(5).price < qv1
                ln = rs.idx - ls.idx
                if (qhd > qls + tol and qhd > qrs + tol and abs(qls - qrs) <= 2.0 * tol and qls > nlLs + tol
                        and qrs > nlRs + tol and hQ >= minHMult * atrVal and prior and ln <= maxPatBars):
                    slR = sg * slQ
                    if isClean(v1.idx, v1.price, slR, v1.idx, rs.idx, -sg, tol):
                        t1 = hd.idx - ls.idx; t2 = rs.idx - hd.idx
                        ts = float(min(t1, t2)) / max(t1, t2)
                        ps = 1.0 - abs(qls - qrs) / (2.0 * tol)
                        p = newPattern(pid, -sg, ls.idx, rs.idx, 0.5 * ps + 0.5 * ts, 5, 15, 150)
                        setSideLine(p, -sg, ls.idx, lineVal(v1.idx, v1.price, slR, ls.idx), slR)
                        p.height = hQ
                        setStopLvl(p, rs.price)
                        for pv in (ls, v1, hd, v2, rs): addPt(p, pv.idx, pv.price)
                        return p
        return None

    def coreFlag(sg, pid):
        atrVal = S['atr']; nn = len(zz)
        caseA = nn >= 5 and zzAt(0).dir == -sg
        caseB = nn >= 4 and zzAt(0).dir == sg
        if caseA or caseB:
            tol = atrVal * tolMult; o = 1 if caseA else 0
            base, top, v1, e2, nw = zzAt(3 + o), zzAt(2 + o), zzAt(1 + o), zzAt(o), zzAt(0)
            qBase, qTop, qv1, qe2 = sg * base.price, sg * top.price, sg * v1.price, sg * e2.price
            pole = qTop - qBase; poleBars = top.idx - base.idx; flagBars = nw.idx - top.idx
            if pole >= poleMult * atrVal and 0 < poleBars <= maxPoleBars and 0 < flagBars <= maxFlagBars and e2.idx > top.idx:
                slU = (qe2 - qTop) / (e2.idx - top.idx); slL = slU; qv2 = qv1
                if caseA and nw.idx > v1.idx:
                    qv2 = sg * nw.price; slL = (qv2 - qv1) / (nw.idx - v1.idx)
                dUq = slU * flagBars; dLq = slL * flagBars
                qMin = min(qv1, qv2); retr = (qTop - qMin) / pole
                wTop = qTop - (qv1 + slL * (top.idx - v1.idx))
                wEnd = (qTop + slU * (nw.idx - top.idx)) - (qv1 + slL * (nw.idx - v1.idx))
                parallel = abs(dUq - dLq) <= tol; counter = dUq <= tol and dLq <= tol
                if parallel and counter and retr <= maxFlagRetr and wTop > 0 and wEnd > 0 and wTop <= 0.6 * pole:
                    if isClean(top.idx, top.price, sg * slU, top.idx, nw.idx, sg, tol) and isClean(v1.idx, v1.price, sg * slL, v1.idx, nw.idx, -sg, tol):
                        s = 0.5 * (1.0 - abs(dUq - dLq) / tol) + 0.5 * clamp01(pole / (2.0 * poleMult * atrVal))
                        p = newPattern(pid, sg, base.idx, nw.idx, s, 4 if caseA else 3, 8, 60)
                        setSideLine(p, sg, top.idx, top.price, sg * slU)
                        setSideLine(p, -sg, top.idx, lineVal(v1.idx, v1.price, sg * slL, top.idx), sg * slL)
                        p.height = pole
                        setStopLvl(p, sg * qMin)
                        for pv in (base, top, v1, e2): addPt(p, pv.idx, pv.price)
                        if caseA: addPt(p, nw.idx, nw.price)
                        return p
        return None

    def corePennant(sg, pid):
        atrVal = S['atr']; nn = len(zz)
        if nn >= 5 and zzAt(0).dir == -sg:
            tol = atrVal * tolMult
            base, top, v1, e2, v2 = zzAt(4), zzAt(3), zzAt(2), zzAt(1), zzAt(0)
            qBase, qTop, qv1, qe2, qv2 = sg * base.price, sg * top.price, sg * v1.price, sg * e2.price, sg * v2.price
            pole = qTop - qBase; poleBars = top.idx - base.idx; flagBars = v2.idx - top.idx
            if pole >= poleMult * atrVal and 0 < poleBars <= maxPoleBars and 0 < flagBars <= maxFlagBars and e2.idx > top.idx and v2.idx > v1.idx:
                slU = (qe2 - qTop) / (e2.idx - top.idx); slL = (qv2 - qv1) / (v2.idx - v1.idx)
                qMin = min(qv1, qv2); retr = (qTop - qMin) / pole
                wTop = qTop - (qv1 + slL * (top.idx - v1.idx))
                wEnd = (qTop + slU * (v2.idx - top.idx)) - qv2
                if slU < 0 and slL > 0 and wTop > 0 and wEnd > 0 and wEnd < wTop * 0.75 and wTop <= 0.5 * pole and retr <= maxFlagRetr:
                    if isClean(top.idx, top.price, sg * slU, top.idx, v2.idx, sg, tol) and isClean(v1.idx, v1.price, sg * slL, v1.idx, v2.idx, -sg, tol):
                        s = 0.5 * clamp01(1.0 - wEnd / wTop) + 0.5 * clamp01(pole / (2.0 * poleMult * atrVal))
                        p = newPattern(pid, sg, base.idx, v2.idx, s, 4, 8, 60)
                        setSideLine(p, sg, top.idx, top.price, sg * slU)
                        setSideLine(p, -sg, top.idx, lineVal(v1.idx, v1.price, sg * slL, top.idx), sg * slL)
                        p.height = pole
                        setStopLvl(p, sg * qMin)
                        apexOff = wTop / (slL - slU)
                        if apexOff < 5000: p.expireIdx = min(p.expireIdx, top.idx + pround(apexOff))
                        for pv in (base, top, v1, e2, v2): addPt(p, pv.idx, pv.price)
                        return p
        return None

    def coreCup(sg, pid):
        atrVal = S['atr']; nn = len(zz)
        if nn >= 5 and zzAt(0).dir == -sg:
            tol = atrVal * tolMult
            hd, r2 = zzAt(0), zzAt(1); qR2 = sg * r2.price
            r1 = bot = None; qBot = na
            for k in range(2, nn):
                pv = zzAt(k)
                if r2.idx - pv.idx > maxPatBars: break
                q = sg * pv.price
                if pv.dir == -sg:
                    if isna(qBot) or q < qBot: qBot = q; bot = pv
                else:
                    if abs(q - qR2) <= 2.0 * tol and r2.idx - pv.idx >= cupMinBars:
                        r1 = pv; break
                    if q > qR2 + tol: break
            if r1 is not None and bot is not None:
                qR1 = sg * r1.price; depth = min(qR1, qR2) - qBot
                width = r2.idx - r1.idx; handleBars = hd.idx - r2.idx
                if depth >= minHMult * atrVal and width > 0 and handleBars > 0 and handleBars * 2 <= width:
                    botPos = float(bot.idx - r1.idx) / width
                    retr = (qR2 - sg * hd.price) / depth
                    if 0.2 <= botPos <= 0.8 and 0 < retr <= handleRetr:
                        inLow = cnt = 0; half = qBot + depth * 0.5
                        for b in range(r1.idx, r2.idx + 1):
                            c = closeAt(b)
                            if not isna(c):
                                cnt += 1
                                if sg * c < half: inLow += 1
                        frac = float(inLow) / cnt if cnt > 0 else 0.0
                        if frac >= 0.25:
                            s = 0.5 * clamp01(1.0 - abs(qR1 - qR2) / (2.0 * tol)) + 0.5 * clamp01(frac / 0.5)
                            p = newPattern(pid, sg, r1.idx, hd.idx, s, 4, 30, 250)
                            setSideLine(p, sg, r1.idx, r2.price, 0.0)
                            p.height = depth
                            setStopLvl(p, hd.price)
                            for pv in (r1, bot, r2, hd): addPt(p, pv.idx, pv.price)
                            return p
        return None

    def tlDet(g, kind):
        atrVal = S['atr']; tol = atrVal * tolMult
        if not (g.ok and g.touches >= minTouches and g.wStart >= minHMult * atrVal): return None
        if kind == 'RW' and g.dU > tol and g.dL > tol and g.lo.slope > g.up.slope and g.wEnd < g.wStart * 0.85: return makeTL(g, ID_RW, -1, True)
        if kind == 'FW' and g.dU < -tol and g.dL < -tol and g.up.slope < g.lo.slope and g.wEnd < g.wStart * 0.85: return makeTL(g, ID_FW, 1, True)
        if kind == 'AT' and abs(g.dU) <= tol and g.dL > tol and g.wEnd < g.wStart * 0.85: return makeTL(g, ID_AT, 1, True)
        if kind == 'DT' and abs(g.dL) <= tol and g.dU < -tol and g.wEnd < g.wStart * 0.85: return makeTL(g, ID_DTR, -1, True)
        if kind == 'ST' and g.dU < -tol and g.dL > tol and g.wEnd < g.wStart * 0.85: return makeTL(g, ID_ST, 0, True)
        if kind == 'RE' and abs(g.dU) <= tol and abs(g.dL) <= tol and abs(g.wStart - g.wEnd) <= tol: return makeTL(g, ID_RECT, 0, False)
        return None

    def registerPattern(p):
        if p is None: return False
        for j in range(len(p.px)):
            if p.px[j] >= p.startIdx:
                y = p.py[j]
                p.topLvl = y if isna(p.topLvl) else max(p.topLvl, y)
                p.botLvl = y if isna(p.botLvl) else min(p.botLvl, y)
        for o in pats:
            if o.pid == p.pid and o.status == 0 and not o.gone:
                if p.startIdx <= o.lastIdx: o.gone = True
                else: o.status = 4; o.reason = "vervangen"
        regCounter[0] += 1; p.regId = regCounter[0]; pats.append(p)
        return True

    def fail(p, why): p.status = 4; p.reason = why

    def breakout(p, bdir, lvl, trig):
        i = S['bar']; atrVal = S['atr']; close = C[i]; volume = V[i]; vs = volSma[i]; ev = ema[i]
        if p.dir == 0: p.dir = bdir
        volOk = (not useVolF) or isna(volume) or isna(vs) or volume > vs * volMult
        trendOk = trendMode == "Uit" or isna(ev) or (trendMode == "Slim" and not isCont(p.pid)) or (close > ev if bdir == 1 else close < ev)
        chase = bdir * (close - trig)
        vPts = 10.0 if (isna(volume) or isna(vs) or vs <= 0) else 20.0 * clamp01((volume / vs - 0.8) / 1.2)
        p.score = min(100.0, p.baseScore + vPts)
        stp = p.stopBull if bdir == 1 else p.stopBear
        tgt = lvl + bdir * p.height
        risk = na if isna(stp) else bdir * (close - stp)
        reward = bdir * (tgt - close)
        if not dirAllowed(bdir): fail(p, "richting")
        elif not volOk or not trendOk: fail(p, "filter")
        elif p.score < minScore: fail(p, "score")
        elif isna(stp) or risk <= 0 or reward <= 0: fail(p, "R:R ongeldig")
        elif reward / risk < minRR: fail(p, "R:R te laag")
        elif chase > maxChase * atrVal: fail(p, "te ver doorgeschoten")
        elif QF['on'] and ((QF['noFlag'] and p.pid in (ID_BUF, ID_BUP, ID_BEF, ID_BEP))
                           or (not isna(ema50[i]) and bdir * 100 * (close / ema50[i] - 1) > QF['maxEma50'])
                           or (not isna(rsiv[i]) and (rsiv[i] > QF['maxRsi'] if bdir == 1 else rsiv[i] < 100 - QF['maxRsi']))
                           or chase > QF['maxChase'] * atrVal): fail(p, "kwaliteitsfilter")
        else:
            p.status = 1; p.brkIdx = i; p.entry = close; p.tgt = tgt; p.stp = stp; p.rr = reward / risk
            p.rtLvl = trig if trig != lvl else na; p.trig = trig; p.lvl = lvl
            st["brk"] += 1
            events.append(p)

    def trackGoal(p):
        i = S['bar']; atrVal = S['atr']
        if not isna(p.brkIdx) and p.goalRes == 0 and i > p.brkIdx:
            m = atrVal * rtMargin
            ref = p.rtLvl if not isna(p.rtLvl) else (lineVal(p.ux1, p.uy1, p.uSlope, i) if p.dir == 1 else lineVal(p.lx1, p.ly1, p.lSlope, i))
            touch = L[i] <= ref + m if p.dir == 1 else H[i] >= ref - m
            goal = p.entry * (1 + goalPct / 100) if p.dir == 1 else p.entry * (1 - goalPct / 100)
            hit = H[i] >= goal if p.dir == 1 else L[i] <= goal
            if touch and not p.retested: p.retested = True
            if hit:
                p.goalBarsTo = i - p.brkIdx
                if p.retested: p.goalRes = 2; st["aft"] += 1
                else: p.goalRes = 1; st["dir"] += 1
            elif i - p.brkIdx >= goalBars:
                p.goalRes = 3; st["no"] += 1

    def updateState(p):
        if p.gone: return
        i = S['bar']; atrVal = S['atr']; buf = atrVal * brkBufMult
        if p.status == 0:
            uv = lineVal(p.ux1, p.uy1, p.uSlope, i) if p.hasU else na
            lv = lineVal(p.lx1, p.ly1, p.lSlope, i) if p.hasL else na
            inval = False
            if p.dir == 1 and not isna(p.stopBull) and L[i] < p.stopBull: inval = True
            if p.dir == -1 and not isna(p.stopBear) and H[i] > p.stopBear: inval = True
            if p.failOpp and p.dir == 1 and p.hasL and C[i] < lv - buf: inval = True
            if p.failOpp and p.dir == -1 and p.hasU and C[i] > uv + buf: inval = True
            if inval: fail(p, "ongeldig")
            elif i > p.expireIdx: fail(p, "verlopen")
            else:
                strict = brkLvlMode != "Neckline / trendlijn"
                upTrig = (max(uv, p.topLvl) if strict and not isna(p.topLvl) else uv) if p.hasU else na
                dnTrig = (min(lv, p.botLvl) if strict and not isna(p.botLvl) else lv) if p.hasL else na
                bdir = 0
                if p.dir >= 0 and p.hasU and C[i] > upTrig + buf: bdir = 1
                elif p.dir <= 0 and p.hasL and C[i] < dnTrig - buf: bdir = -1
                if bdir != 0: breakout(p, bdir, uv if bdir == 1 else lv, upTrig if bdir == 1 else dnTrig)
        elif p.status == 1:
            hitS = L[i] <= p.stp if p.dir == 1 else H[i] >= p.stp
            hitT = H[i] >= p.tgt if p.dir == 1 else L[i] <= p.tgt
            if hitS: p.status = 3; p.stopBar = i
            elif hitT: p.status = 2
            elif i - p.brkIdx >= maxTradeBars: p.status = 5
        trackGoal(p)

    def isVisible(p):
        v = (not isna(p.brkIdx)) or (formMode == "Actueel" and p.status == 0) or formMode == "Alles" or (formMode != "Uit" and p.regId == regCounter[0])
        if not showFailed and p.status == 3: v = False
        return v

    def addPivot(price, idx, d):
        if zz and zz[-1].dir == d:
            lp = zz[-1]
            if (d == 1 and price > lp.price) or (d == -1 and price < lp.price):
                lp.price = price; lp.idx = idx; return True
            return False
        zz.append(Pivot(price, idx, d))
        if len(zz) > MAX_PIV: zz.pop(0)
        return True

    for i in range(n):
        S['bar'] = i; S['atr'] = atr[i]
        ph = pivhigh(i); pl = pivlow(i)
        changed = False
        if not isna(ph): changed = addPivot(ph, i - rightBars, 1)
        if not isna(pl):
            c2 = addPivot(pl, i - rightBars, -1); changed = changed or c2
        if changed and len(zz) >= 4 and not isna(atr[i]) and atr[i] > 0:
            pTT = coreTriple(1, ID_TT)
            if pTT is not None: registerPattern(pTT)
            else: registerPattern(coreDouble(1, ID_DT))
            pTB = coreTriple(-1, ID_TB)
            if pTB is not None: registerPattern(pTB)
            else: registerPattern(coreDouble(-1, ID_DB))
            registerPattern(coreHS(1, ID_HS)); registerPattern(coreHS(-1, ID_IHS))
            gotFlag = False
            pBu = corePennant(1, ID_BUP)
            if pBu is None: pBu = coreFlag(1, ID_BUF)
            if pBu is not None: gotFlag = True; registerPattern(pBu)
            pBe = corePennant(-1, ID_BEP)
            if pBe is None: pBe = coreFlag(-1, ID_BEF)
            if pBe is not None: gotFlag = True; registerPattern(pBe)
            if not gotFlag:
                g = analyzeTL()
                if g.ok:
                    for k in ('RW', 'FW', 'AT', 'DT', 'ST', 'RE'): registerPattern(tlDet(g, k))
            registerPattern(coreCup(1, ID_CUP)); registerPattern(coreCup(-1, ID_ICUP))
        for p in list(pats): updateState(p)
        for j in range(len(pats) - 1, -1, -1):
            p = pats[j]
            newest = p.regId == regCounter[0] and formMode != "Uit"
            goalOpen = not isna(p.brkIdx) and p.goalRes == 0
            if p.gone or (not showFailed and ((p.status == 3 and not goalOpen) or (p.status == 4 and not newest))) or (p.status == 4 and isna(p.brkIdx) and formMode != "Alles" and not newest):
                pats.pop(j)
        while len(pats) > maxDrawn:
            rm = 0
            for j, q in enumerate(pats):
                if q.status >= 2 and (isna(q.brkIdx) or q.goalRes != 0): rm = j; break
            pats.pop(rm)
    return events, st, atr, ema, volSma
