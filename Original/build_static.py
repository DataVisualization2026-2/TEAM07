"""
Flask 대시보드를 GitHub Pages용 정적 사이트로 만든다.
- 지역(17) x 기준(3) = 51개 화면을 미리 렌더링해 HTML 파일로 저장
- 우리 동네 조회, 추천 1/3/5곳, 직접 고른 위치의 숫자 결과는 미리 계산한 데이터로 브라우저에서 바로 바뀜
사용: python build_static.py <프로젝트 폴더> <출력 폴더>
"""
import sys, os, re, io, json, base64, html
from PIL import Image

PROJ, OUT = sys.argv[1], sys.argv[2]
os.chdir(PROJ); sys.path.insert(0, PROJ)
import app as M
import analysis as A

os.makedirs(OUT, exist_ok=True)
CSS = open("static/style.css", encoding="utf8").read()
client = M.app.test_client()
SIDOS = ["전체"] + list(M.SIDO_LIST)
CRITS = list(A.CRITERIA.keys())


def fname(i, crit):
    return "index.html" if (i == 0 and crit == "local30") else f"v{i:02d}_{crit}.html"


def shrink(h):
    """그래프 PNG를 128색으로 줄여 용량을 약 1/3로"""
    def rep(m):
        im = Image.open(io.BytesIO(base64.b64decode(m.group(1)))).convert("RGB").quantize(colors=128, method=2)
        buf = io.BytesIO(); im.save(buf, "PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    return re.sub(r"data:image/png;base64,([A-Za-z0-9+/=]+)", rep, h)


def render(sido, crit, auto):
    q = {"sido": sido, "crit": crit, "mode": "png", "auto": str(auto)}
    return shrink(client.get("/", query_string=q).get_data(as_text=True))


def sim_fragment(h):
    """시뮬레이션 결과(요약 + 그래프 2개) 부분만 잘라 냄"""
    i = h.find('<div class="sim-summary">')
    if i < 0:
        return ""
    j = h.index("</section>", i)
    return h[i:j]


EXTRA_CSS = """
.foot .static-note{margin:0 0 10px;padding-bottom:10px;border-bottom:1px solid #1D4269;color:#9FB3C8;font-size:13px}
.static-note code{background:#fff;padding:1px 5px;border-radius:4px}
select:disabled,button:disabled{opacity:.55;cursor:not-allowed}
.pick-note{font-size:13px;color:#666;margin-top:6px}
"""


def lookup_data(full, scope):
    d = {}
    for r in scope.sort_values("rid").itertuples():
        near = A.lookup(M.REGIONS, M.ER, r.rid)
        d[r.rid] = dict(m=round(float(r.minutes), 1), km=round(float(r.km), 1), er=r.nearest_er,
                        lat=float(r.lat), lon=float(r.lon),
                        near=[[n["name"], n["grade"], round(float(n["km"]), 1), round(float(n["min"]))] for n in near])
    return d


def pick_data(full, scope, sido, crit):
    """사각지대 후보 한 곳씩 신설했을 때의 숫자 결과"""
    before = A.summary(scope)["blind_pop"]
    res = {}
    for rid in scope[scope["blind"]]["rid"]:
        r = M.REGIONS[M.REGIONS["rid"] == rid].iloc[0]
        ne = A.new_er_frame([dict(rid=rid, lat=r["lat"], lon=r["lon"])])
        af = A.compute(M.REGIONS, M.ER, crit, extra=ne)
        af = af if sido == "전체" else af[af["sido"] == sido]
        after = A.summary(af)["blind_pop"]
        res[rid] = [int(before), int(after)]
    return res


JS = r"""
<script>
const SIDOS = __SIDOS__, CUR = __CUR__, LOOK = __LOOK__, PICK = __PICK__, LIMIT = __LIMIT__, CLABEL = __CLABEL__;
function fileOf(i, c){ return (i===0 && c==='local30') ? 'index.html' : 'v'+String(i).padStart(2,'0')+'_'+c+'.html'; }
function goView(){
  const i = SIDOS.indexOf(document.getElementById('selSido').value);
  const c = document.getElementById('selCrit').value;
  location.href = './' + fileOf(i, c) + (location.hash || '');
}
function fmt(n){ return n.toLocaleString('ko-KR'); }
function doLookup(){
  const rid = document.getElementById('selDong').value, d = LOOK[rid], box = document.getElementById('lookupBox');
  if(!d){ box.innerHTML=''; return; }
  const cls = d.m > LIMIT ? 'bad' : (d.m > LIMIT*0.7 ? 'warn' : 'good');
  const txt = d.m > LIMIT ? '⚠ 골든타임 밖 (사각지대)' : (d.m > LIMIT*0.7 ? '△ 골든타임 경계' : '✓ 골든타임 안');
  const rows = d.near.map((n,k)=>`<tr><td>${k+1}</td><td>${n[0]}</td><td>${n[1]}</td><td>${n[2].toFixed(1)}km</td><td>${n[3]}분</td></tr>`).join('');
  const bb = `${d.lon-0.12}%2C${d.lat-0.08}%2C${d.lon+0.12}%2C${d.lat+0.08}`;
  box.innerHTML = `<div class="lookup"><div><p class="verdict ${cls}">${txt}</p>
    <p><strong>${rid}</strong> · 기준 [${CLABEL}]에 맞는 가장 가까운 기관 <strong>${d.er}</strong>까지 약 <strong>${Math.round(d.m)}분</strong> (${d.km.toFixed(1)}km 직선거리)</p>
    <table><thead><tr><th>가까운 순</th><th>기관명</th><th>등급</th><th>직선거리</th><th>예상 시간</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="hint">※ 응급실 운영 여부와 병상은 수시로 바뀝니다. 실제 응급 상황에서는 119에 먼저 연락하세요.</p></div>
    <iframe title="선택 지역 지도" loading="lazy" src="https://www.openstreetmap.org/export/embed.html?bbox=${bb}&layer=mapnik&marker=${d.lat}%2C${d.lon}"></iframe></div>`;
}
function showAuto(n){
  [1,3,5].forEach(k=>{ const el=document.getElementById('auto'+k); if(el) el.style.display = (k===n?'':'none');
    const b=document.getElementById('btnAuto'+k); if(b) b.classList.toggle('on', k===n); });
  document.getElementById('pickBox').innerHTML='';
}
function doPick(){
  const rid = document.getElementById('selPick').value; if(!rid || !PICK[rid]) return;
  const [b,a] = PICK[rid];
  [1,3,5].forEach(k=>{ const el=document.getElementById('auto'+k); if(el) el.style.display='none';
    const bt=document.getElementById('btnAuto'+k); if(bt) bt.classList.remove('on'); });
  document.getElementById('pickBox').innerHTML = `<div class="sim-summary"><p>신설 위치: <strong>${rid}</strong></p>
    <p class="big">골든타임 밖 인구 <b>${fmt(b)}</b> → <b>${fmt(a)}</b> <span class="down">▼ ${fmt(b-a)}명</span></p></div>
    <p class="pick-note">직접 고른 위치는 숫자 결과만 보여 줍니다. 신설 전후 그래프는 '추천 1·3·5곳' 버튼이나 Flask 실행 화면에서 볼 수 있습니다.</p>`;
}
document.addEventListener('DOMContentLoaded', ()=>{ doLookup(); showAuto(5); });
</script>
"""


def transform(h, i, crit, frags, look, pick):
    h = h.replace('<link rel="stylesheet" href="/static/style.css">', "<style>\n" + CSS + EXTRA_CSS + "</style>")
    h = h.replace('<form method="get" action="/" class="controls">', '<form class="controls" onsubmit="return false">')
    h = h.replace('<select name="sido">', '<select name="sido" id="selSido" onchange="goView()">', 1)
    h = h.replace('<select name="crit">', '<select name="crit" id="selCrit" onchange="goView()">', 1)
    h = h.replace('<select name="mode">', '<select name="mode" disabled title="정적 버전은 PNG만 제공합니다">', 1)
    h = h.replace('<button type="submit">적용하기</button>', '<button type="button" onclick="goView()">적용하기</button>', 1)
    # 우리 동네 조회
    h = h.replace('<select name="dong" class="wide">', '<select name="dong" class="wide" id="selDong" onchange="doLookup()">', 1)
    h = h.replace('<button type="submit" formaction="/#lookup">조회하기</button>', '<button type="button" onclick="doLookup()">조회하기</button>', 1)
    a = h.find('<div class="lookup">', h.find('id="p-lookup"'))
    if a >= 0:
        b = h.index("</iframe>", a)
        b = h.index("</div>", b) + len("</div>")
        h = h[:a] + '<div id="lookupBox"></div>' + h[b:]
    # 신설 시뮬레이션
    h = h.replace('<select name="sim" class="wide">', '<select name="sim" class="wide" id="selPick">', 1)
    h = h.replace('<button type="submit" formaction="/#sim" name="auto" value="0">이 위치에 신설</button>',
                  '<button type="button" onclick="doPick()">이 위치에 신설</button>', 1)
    for n in (1, 3, 5):
        h = re.sub(rf'<button type="submit" formaction="/#sim" name="auto" value="{n}" class="ghost ?(on)?">',
                   f'<button type="button" id="btnAuto{n}" onclick="showAuto({n})" class="ghost">', h, count=1)
    a = h.find('<div class="sim-summary">')
    if a < 0:
        a = h.find('<p class="empty">')
    if a >= 0:
        b = h.index("</section>", a)
        blocks = "".join(f'<div id="auto{n}" style="display:none">{frags[n]}</div>' for n in (1, 3, 5) if frags[n])
        if not blocks:
            blocks = '<p class="empty">이 조건에서는 골든타임 밖 지역이 없어 신설 후보가 없습니다.</p>'
        h = h[:a] + blocks + '<div id="pickBox"></div>\n  ' + h[b:]
    # 안내 문구
    note = ('<p class="static-note">GitHub Pages 제출본입니다. 지역·기준 선택, 우리 동네 조회, 추천 1·3·5곳 신설은 미리 계산해 두어 서버 없이 바뀝니다. '
            'mpld3 보기와 직접 고른 위치의 결과 그래프는 Flask 실행 화면(python app.py)에서 볼 수 있습니다. 원본 코드는 Original 폴더에 있습니다.</p>')
    assert '<footer class="foot">\n  <div class="wrap">' in h
    h = h.replace('<footer class="foot">\n  <div class="wrap">', '<footer class="foot">\n  <div class="wrap">' + note, 1)
    js = (JS.replace("__SIDOS__", json.dumps(SIDOS, ensure_ascii=False))
            .replace("__CUR__", json.dumps([i, crit]))
            .replace("__LOOK__", json.dumps(look, ensure_ascii=False))
            .replace("__PICK__", json.dumps(pick, ensure_ascii=False))
            .replace("__LIMIT__", str(A.CRITERIA[crit]["limit"]))
            .replace("__CLABEL__", json.dumps(A.CRITERIA[crit]["label"], ensure_ascii=False)))
    h = h.replace("</body>", js + "\n</body>")
    assert 'href="/static' not in h and "formaction=\"/" not in h, "남은 서버 경로"
    return h


total = 0
for i, sido in enumerate(SIDOS):
    for crit in CRITS:
        full = A.compute(M.REGIONS, M.ER, crit)
        scope = full if sido == "전체" else full[full["sido"] == sido]
        base = render(sido, crit, 5)
        frags = {5: sim_fragment(base), 1: sim_fragment(render(sido, crit, 1)), 3: sim_fragment(render(sido, crit, 3))}
        h = transform(base, i, crit, frags, lookup_data(full, scope), pick_data(full, scope, sido, crit))
        p = os.path.join(OUT, fname(i, crit))
        open(p, "w", encoding="utf8").write(h)
        total += len(h.encode())
        print(fname(i, crit), sido, crit, f"{len(h.encode())/1e3:.0f}KB", flush=True)
print(f"total {total/1e6:.1f}MB")
