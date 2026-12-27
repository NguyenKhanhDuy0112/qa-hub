#!/usr/bin/env python3
"""qa.py - quản lý hub test. Chỉ dùng thư viện chuẩn. Chạy `qa.py -h`."""
import argparse, datetime as dt, json, os, re, shutil, ssl, subprocess, sys, tempfile
import unicodedata, urllib.error, urllib.request, zipfile
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
HUB_FILES = (("gitignore", ".gitignore"), ("README.md", "README.md"), ("mcp.json", ".mcp.json"), ("package.json", "package.json"),
             ("playwright.config.js", "playwright.config.js"), ("settings.json", ".claude/settings.json"))
POINTER = Path.home() / ".qa-hub-path"
STATES = ("pass", "fail", "blocked", "skip", "flaky")
SECRET_DIRS = {".auth", "node_modules", "test-results", "playwright-report", "evidence", ".git", ".playwright-mcp", "__pycache__"}
STALE_DAYS = 14
LIMIT = 30  # số dòng tối đa mỗi danh sách, để output không ngốn token
# SKILL.md được nạp mỗi lần dùng skill, references/ chỉ khi cần: giữ ngân sách ký tự cho từng loại
BUDGET = {"SKILL.md": 10500, "references/*.md": 6500}
TYPES = ("ui", "api", "a11y", "visual", "perf", "security")
VARIANTS = ("mobile", "tablet", "iphone", "firefox", "webkit")  # khai báo chi tiết trong playwright.config.js
ID_RE = r"\[([a-z0-9-]+-\d+)\]"


def die(msg):
    print("LỖI: " + msg, file=sys.stderr)
    sys.exit(1)


def slug(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or die("tên không hợp lệ")


def rjson(p, default=None):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        die(f"{p} hỏng JSON: {e}")


def wjson(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, p)


# ---------- tìm hub, dự án ----------
def find_hub(arg):
    if arg or os.environ.get("QA_HUB"):
        h = Path(arg or os.environ["QA_HUB"]).expanduser().resolve()
        return h if (h / "projects").is_dir() else die(f"{h} không phải hub. Tạo: qa.py init --path {h}")
    here = Path.cwd()
    cands = [d for d in (here, *here.parents) if (d / ".qa-hub").exists()]
    if POINTER.exists():
        cands.append(Path(POINTER.read_text(encoding="utf-8").strip()))
    cands.append(Path.home() / "qa-hub")
    for c in cands:
        if (c / "projects").is_dir():
            return c.resolve()
    die("chưa có hub trên máy này. Xem references/setup.md (qa.py init, hoặc init --clone <url>)")


def projects(hub):
    return {p.parent.name: rjson(p) for p in sorted((hub / "projects").glob("*/project.json"))}


def host(u):
    m = re.match(r"https?://([^/]+)", u or "")
    return m.group(1).lower() if m else None


def resolve(hub, q):
    allp = projects(hub)
    if q in allp:
        return q, allp[q]
    if host(q):
        hits = [s for s, p in allp.items() if any(host(e.get("url")) == host(q) for e in p["envs"].values())]
    else:
        k = slug(q)
        hits = [s for s, p in allp.items() if k in {s, slug(p["name"]), *map(slug, p["aliases"])}]
        hits = hits or [s for s, p in allp.items() if any(k in slug(x) for x in (s, p["name"], *p["aliases"]))]
    if len(hits) == 1:
        return hits[0], allp[hits[0]]
    if hits:
        die(f"'{q}' khớp nhiều dự án: {', '.join(hits)}")
    die(f"không có dự án '{q}'. Đang có: {', '.join(allp) or '(trống)'}")


def get_env(p, name):
    if not name and (p["envs"].get(p.get("default_env")) or {}).get("kind") == "prod":
        die("môi trường mặc định là prod, phải ghi rõ tên môi trường trong lệnh")
    name = name or p.get("default_env")
    if not name:
        die(f"chưa rõ môi trường. Đang có: {', '.join(p['envs']) or '(trống)'}")
    for k, e in p["envs"].items():
        if k.lower() == name.lower():
            return k, e
    die(f"không có môi trường '{name}'. Đang có: {', '.join(p['envs']) or '(trống)'}")


# ---------- case và kết quả ----------
def pdir(hub, s):
    return hub / "projects" / s


def load_cases(hub, s):
    out = []
    for f in sorted((pdir(hub, s) / "features").glob("*/cases.json")):
        out += [dict(c, feature=f.parent.name) for c in rjson(f, [])]
    return out


def impact(c):
    """0 chỉ đọc, 1 tạo mới, 2 sửa/xóa. Không khai báo thì coi như 2."""
    w = c.get("writes")
    return 0 if w is False else 1 if w == "create" else 2


def needs_ok(c, e):
    return impact(c) == 2 or (impact(c) == 1 and e["kind"] == "prod")


def latest(hub, s, env, on=None):
    """Kết quả mới nhất của từng case trên một môi trường và một thiết bị/trình duyệt."""
    res = {}
    for f in sorted((pdir(hub, s) / "runs").glob("*.json")):
        r = rjson(f)
        if r["env"] == env and r.get("on") == on:
            for cid, v in r["results"].items():
                res[cid] = dict(v, at=r["at"])
    return res


def spec_texts(hub, s):
    for f in sorted((pdir(hub, s) / "specs").rglob("*")):
        if f.is_file() and f.suffix in (".js", ".ts", ".mjs"):
            yield f.read_text(encoding="utf-8")


def automated(hub, s):
    return {i for t in spec_texts(hub, s) for i in re.findall(ID_RE, t)}


def spec_facts(hub, s):
    """id -> (mức theo tag: 0/1/2, có gọi API sửa/xóa không). Đọc tĩnh nên chỉ là lớp cảnh báo thêm."""
    out = {}
    for t in spec_texts(hub, s):
        ms = list(re.finditer(r"\btest(?:\.(?:only|skip|fixme|fail|slow))?\(\s*(['\"`])(.*?)\1", t))
        for m, nxt in zip(ms, [*ms[1:], None]):
            body = t[m.start():nxt.start() if nxt else len(t)]
            head = body[:body.find("=>")] if "=>" in body else m.group(2)
            tag = 2 if "@change" in head else 1 if "@write" in head else 0
            mut = bool(re.search(r"(?i)(?:request|api|ctx|context)\w*\s*\.\s*(?:put|patch|delete)\(", body))
            for i in re.findall(ID_RE, m.group(2)):
                old = out.get(i, (0, False))
                out[i] = (max(tag, old[0]), mut or old[1])
    return out


def age(at):
    return (dt.datetime.now() - dt.datetime.strptime(at, "%Y-%m-%dT%H:%M:%S")).days


def scope(cs, a):
    if a.feature:
        cs = [c for c in cs if c["feature"] == slug(a.feature)]
    if a.task:
        cs = [c for c in cs if slug(a.task) in [slug(t) for t in str(c.get("task") or "").split(",") if t.strip()]]
    if getattr(a, "pri", None):
        cs = [c for c in cs if c.get("pri", "P2") == a.pri.upper()]
    if getattr(a, "type", None):
        cs = [c for c in cs if c.get("type", "ui") == a.type]
    return cs


def pick(hub, s, env, e, a):
    cs, last = scope(load_cases(hub, s), a), latest(hub, s, env, a.on)
    st = lambda c: last.get(c["id"], {}).get("s")
    if a.allow_write and not a.id:
        die("--allow-write phải đi kèm --id để chỉ mở đúng case người dùng đã đồng ý")
    if a.id:
        cs = [c for c in cs if c["id"] in a.id]
        if len(cs) != len(set(a.id)):
            die("không tìm thấy đủ case: " + ", ".join(a.id))
    elif a.failed:
        cs = [c for c in cs if st(c) in ("fail", "flaky", "blocked")]
    elif not (a.all or a.feature or a.task or a.pri or a.type):
        cs = [c for c in cs if st(c) != "pass" or age(last[c["id"]]["at"]) > STALE_DAYS]
    held = []
    if not a.allow_write:
        held = [c for c in cs if needs_ok(c, e)]
        cs = [c for c in cs if not needs_ok(c, e)]
    rank = {"fail": 0, "flaky": 1, "blocked": 1, None: 2}
    cs.sort(key=lambda c: (rank.get(st(c), 3), c.get("pri", "P2"), c["id"]))
    return cs, held, last


def save_run(hub, s, env, results, task=None, build=None, by="tay", on=None):
    now = dt.datetime.now()
    d = pdir(hub, s) / "runs"
    base = f"{now:%Y%m%d-%H%M%S-%f}-{slug(env)}"
    wjson(d / f"{base}.json", {"at": now.strftime("%Y-%m-%dT%H:%M:%S"), "env": env, "task": task,
                               "build": build, "by": by, **({"on": on} if on else {}), "results": results})


def counts(results):
    n = {}
    for v in results:
        n[v] = n.get(v, 0) + 1
    return ", ".join(f"{n[k]} {k}" for k in (*STATES, "chưa chạy") if k in n) or "0 case"


# ---------- lệnh ----------
def c_init(a):
    here = next((d for d in (Path.cwd(), *Path.cwd().parents) if (d / ".qa-hub").exists()), None)
    h = Path(a.path or a.hub or (not a.clone and here) or "~/qa-hub").expanduser().resolve()
    if a.clone:
        if h.exists() and any(h.iterdir()):
            die(f"{h} đã tồn tại và không trống")
        if subprocess.run(["git", "clone", "--", a.clone, str(h)]).returncode:
            die("clone thất bại")
        if not (h / ".qa-hub").exists():  # nhánh mặc định của remote có thể không phải main
            subprocess.run(["git", "-C", str(h), "checkout", "-q", "main"], stderr=subprocess.DEVNULL)
    elif h.exists() and any(h.iterdir()) and not (h / ".qa-hub").exists():
        die(f"{h} đã có nội dung khác, chọn --path khác")
    (h / "projects").mkdir(parents=True, exist_ok=True)
    (h / ".qa-hub").touch()
    (h / "projects" / ".gitkeep").touch()  # git và zip bỏ qua thư mục rỗng
    skill = h / ".claude" / "skills" / ASSETS.parent.name
    if not skill.exists():  # hub mang theo skill, clone về là dùng được
        shutil.copytree(ASSETS.parent, skill, ignore=shutil.ignore_patterns("__pycache__"))
    for src, dst in HUB_FILES:
        if not (h / dst).exists():
            shutil.copyfile(ASSETS / "hub" / src, h / dst)
    if shutil.which("git") and not (h / ".git").exists():
        subprocess.run(["git", "init", "-q", str(h)])
        subprocess.run(["git", "-C", str(h), "symbolic-ref", "HEAD", "refs/heads/main"])
    POINTER.write_text(str(h), encoding="utf-8")
    print(f"Hub: {h} ({len(projects(h))} dự án)")


def c_list(a, hub):
    for s, p in projects(hub).items():
        n = len(load_cases(hub, s))
        print(f"{s} | {p['name']} | env: {', '.join(p['envs']) or '-'} | {n} case")
        print_handoff(last_handoff(hub, s), "  ")
    if not projects(hub):
        print("(chưa có dự án)")


def last_handoff(hub, s):
    fs = sorted((pdir(hub, s) / "handoff").glob("*.json"))
    return rjson(fs[-1]) if fs else None


def print_handoff(h, pre=""):
    if h and not h.get("done"):
        print(f"{pre}ĐANG DỞ ({h['at'][:16].replace('T', ' ')}, {h.get('env') or '?'}"
              f"{', task ' + h['task'] if h.get('task') else ''}): {h['doing']}")
        for k, t in (("next", "tiếp theo"), ("ask", "chờ người dùng")):
            if h.get(k):
                print(f"{pre}  {t}: {h[k]}")


def c_handoff(a, hub):
    s, _ = resolve(hub, a.project)
    if not a.doing and not a.done:
        h = last_handoff(hub, s)
        h = None if h and h.get("done") else h
        if not any((a.env, a.task, a.next, a.ask)):
            return print_handoff(h) if h else print("Không có việc dở.")
        if not h:
            die("chưa có việc dở để cập nhật, thêm --doing")
        for k in ("env", "task", "doing", "next", "ask"):  # chỉ sửa phần được truyền, giữ phần còn lại
            if getattr(a, k) is None:
                setattr(a, k, h.get(k))
    now = dt.datetime.now()
    d = pdir(hub, s) / "handoff"
    old = list(d.glob("*.json"))
    # mỗi lần một file mới để hai máy không xung đột khi đồng bộ
    wjson(d / f"{now:%Y%m%d-%H%M%S-%f}.json",
          {"at": now.strftime("%Y-%m-%dT%H:%M:%S"), "env": a.env, "task": a.task, "doing": a.doing,
           "next": a.next, "ask": a.ask, "done": a.done})
    for f in old:
        f.unlink()
    print("Đã đóng việc dở." if a.done else f'Đã lưu bàn giao. Câu mở chat mới: "Dùng qa-autotest, tiếp tục {s}"')


def c_project(a, hub):
    s = slug(a.slug)
    f = pdir(hub, s) / "project.json"
    p = rjson(f, {"name": a.slug, "aliases": [], "default_env": None, "envs": {}})
    p["aliases"] = sorted({*p["aliases"], *(a.alias or [])})
    for k in ("name", "repo", "stack", "note"):
        if getattr(a, k) is not None:
            p[k] = getattr(a, k)
    if a.rule:
        p["rules"] = [*p.get("rules", []), *(r for r in a.rule if r not in p.get("rules", []))]
    if a.default_env:
        p["default_env"] = a.default_env
    wjson(f, p)
    print(f"Đã lưu dự án {s}")


def c_env(a, hub):
    s, p = resolve(hub, a.project)
    key = next((k for k in p["envs"] if k.lower() == a.env.lower()), a.env)
    e = p["envs"].get(key, {})
    kind = a.kind or e.get("kind")
    if not kind:
        n = a.env.lower()
        kind = ("prod" if re.search(r"prod|prd|live", n) else
                "uat" if re.search(r"uat|stag|test|qa|sit|sandbox", n) else
                "dev" if re.search(r"dev|local", n) else None)
        if re.search(r"non-?pro?d|pre-?pro?d", n):
            kind = None
        if not kind:
            die("không đoán được loại môi trường, thêm --kind dev|uat|prod")
    e["kind"] = kind
    if a.url:
        if not host(a.url):
            die("URL phải bắt đầu bằng http:// hoặc https://")
        if "@" in host(a.url):
            die("đừng để tài khoản/mật khẩu trong URL")
        e["url"] = a.url
    if a.vpn is not None:
        e["vpn"] = a.vpn
    if a.note is not None:
        e["note"] = a.note
    if a.insecure:
        e["insecure"] = a.insecure == "yes"
    if a.vars is not None:
        if "=" in a.vars:
            die("--vars chỉ nhận TÊN biến, giá trị để trong .env." + key)
        e["vars"] = [v.strip() for v in a.vars.split(",") if v.strip()]
    if not e.get("url"):
        die("thiếu --url")
    p["envs"][key] = e
    if not p.get("default_env") and kind != "prod":
        p["default_env"] = key
    wjson(pdir(hub, s) / "project.json", p)
    print(f"Đã lưu {s}/{key} ({kind}{', CHỈ ĐỌC' if kind == 'prod' else ''}). Mặc định: {p.get('default_env') or '-'}")


def summary_line(card):
    if not card.exists():
        return "(chưa có card)"
    m = re.search(r"^> (.+)$", card.read_text(encoding="utf-8"), re.M)
    return m.group(1)[:110] if m and not m.group(1).startswith("(một dòng") else "(card chưa điền)"


def c_brief(a, hub):
    s, p = resolve(hub, a.project)
    print(f"# {s} - {p['name']}" + (f" | {p['stack']}" if p.get("stack") else ""))
    for k in ("repo", "note"):
        if p.get(k):
            print(f"{k}: {p[k]}")
    for r in p.get("rules", []):
        print(f"QUY TẮC: {r}")
    print_handoff(last_handoff(hub, s))
    if not p["envs"]:
        print("CHƯA CÓ MÔI TRƯỜNG: qa.py env ...")
        return
    env, e = get_env(p, a.env)
    print(f"env: {env} [{e['kind']}{', CHỈ ĐỌC' if e['kind'] == 'prod' else ''}] {e['url']}"
          f"  (khác: {', '.join(k for k in p['envs'] if k != env) or '-'})")
    if e.get("vpn"):
        print(f"VPN: {e['vpn']}")
    if e.get("note"):
        print(f"lưu ý: {e['note']}")
    if e.get("vars"):
        miss = missing_vars(hub, s, env, e)
        print(f"biến: {', '.join(e['vars'])}" + (f" | CHƯA ĐIỀN: {', '.join(miss)}" if miss else " | đủ"))
    cs, last, auto = load_cases(hub, s), latest(hub, s, env), automated(hub, s)
    if a.task:
        tf = pdir(hub, s) / "tasks" / (slug(a.task) + ".md")
        if not tf.exists():
            print(f"task {a.task}: chưa có")
        else:
            acs = re.findall(r"^- (AC\d+)", tf.read_text(encoding="utf-8"), re.M)
            cov = {x.strip() for c in scope(cs, a) for x in str(c.get("ac") or "").split(",")}
            print(f"task: {tf}\nAC: {len(acs)} | CHƯA PHỦ: {', '.join(x for x in acs if x not in cov) or 'không'}")
    fdir = pdir(hub, s) / "features"
    names = sorted(d.name for d in fdir.iterdir() if d.is_dir()) if fdir.exists() else []
    if a.feature:
        names = [n for n in names if n == slug(a.feature)] or print(f"tính năng {a.feature}: chưa có") or []
    elif a.task:
        names = sorted({c["feature"] for c in scope(cs, a)})
    print("\n## Tính năng" if names else "\n(chưa có tính năng nào được ghi nhớ)")
    for n in capped(names, a):
        mine = [c for c in cs if c["feature"] == n]
        ats = [last[c["id"]]["at"][:10] for c in mine if c["id"] in last]
        print(f"- {n}: {summary_line(fdir / n / 'card.md')} | {counts([last.get(c['id'], {}).get('s', 'chưa chạy') for c in mine])}"
              f" | auto {sum(c['id'] in auto for c in mine)}/{len(mine)}" + (f" | {max(ats)}" if ats else ""))
    for on in VARIANTS:
        lv = latest(hub, s, env, on)
        mine = [lv[c["id"]]["s"] for c in scope(cs, a) if c["id"] in lv]
        if mine:
            print(f"trên {on}: {counts(mine)}")
    if a.feature and names:
        print(f"card: {fdir / names[0] / 'card.md'}")
    bad = [c for c in scope(cs, a) if last.get(c["id"], {}).get("s") == "fail"]
    if bad:
        print(f"\n## Đang fail trên {env}")
        for c in bad[:10]:
            print(f"- {c['id']} {c['title']}: {last[c['id']].get('note') or '-'}")
        if len(bad) > 10:
            print(f"... và {len(bad) - 10} case nữa (qa.py plan --failed)")


def c_feature(a, hub):
    s, _ = resolve(hub, a.project)
    f = pdir(hub, s) / "features" / slug(a.feature) / "card.md"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        t = (ASSETS / "feature.md").read_text(encoding="utf-8")
        f.write_text(t.replace("{name}", a.name or a.feature), encoding="utf-8")
        print("Đã tạo, hãy điền:")
    print(f)


def c_task(a, hub):
    s, _ = resolve(hub, a.project)
    f = pdir(hub, s) / "tasks" / (slug(a.task) + ".md")
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text((ASSETS / "task.md").read_text(encoding="utf-8").replace("{id}", a.task), encoding="utf-8")
        print("Đã tạo, hãy điền:")
    print(f)


def c_case_add(a, hub):
    s, _ = resolve(hub, a.project)
    feat = slug(a.feature)
    raw = Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()
    try:
        new = json.loads(raw)
    except ValueError as ex:
        die(f"JSON sai: {ex}")
    new = new if isinstance(new, list) else [new]
    f = pdir(hub, s) / "features" / feat / "cases.json"
    cs = rjson(f, [])
    by = {c["id"]: c for c in cs}
    nums = [int(i.rsplit("-", 1)[1]) for i in by]
    done = []
    for c in new:
        c.pop("feature", None)
        cid = c.get("id")
        if cid:
            if not re.fullmatch(re.escape(feat) + r"-\d+", cid):
                die(f"id '{cid}' phải có dạng {feat}-01")
        else:
            cid = f"{feat}-{max(nums, default=0) + 1:02d}"
        nums.append(int(cid.rsplit("-", 1)[1]))
        m = {**by.get(cid, {}), **c, "id": cid}
        if not m.get("title") or not m.get("expect"):
            die(f"{cid}: thiếu title hoặc expect (chưa lưu gì)")
        if m.get("writes", True) not in (True, False, "create"):
            die(f'{cid}: writes phải là false, "create" hoặc true (chưa lưu gì)')
        if m.get("type", "ui") not in TYPES:
            die(f"{cid}: type phải là {'/'.join(TYPES)} (chưa lưu gì)")
        by[cid] = m
        done.append(cid)
    wjson(f, sorted(by.values(), key=lambda c: int(c["id"].rsplit("-", 1)[1])))
    print("Đã lưu: " + ", ".join(done))


def capped(items, a):
    """In tối đa --limit mục, luôn nói rõ còn bao nhiêu mục chưa in."""
    items = list(items)
    n = a.limit if a.limit > 0 else len(items)
    yield from items[:n]
    if len(items) > n:
        print(f"... còn {len(items) - n} mục chưa in (lọc hẹp hơn, hoặc --limit 0 để xem hết)")


def show(c, last, auto, full=False):
    st = last.get(c["id"], {}).get("s", "chưa chạy")
    print(f"- {c['id']} {c.get('pri', 'P2')} [{st}] {'auto' if c['id'] in auto else 'tay'}"
          f"{('', ' tạo mới', ' SỬA/XÓA')[impact(c)]}{' ' + c['type'] if c.get('type', 'ui') != 'ui' else ''} | {c['title']}")
    if full:
        print(f"    bước: {c.get('steps', '-')}\n    mong đợi: {c['expect']}")


def where(env, on):
    return f"{env} ({on})" if on else env


def c_cases(a, hub):
    s, p = resolve(hub, a.project)
    env, _ = get_env(p, a.env)
    cs, last, auto = scope(load_cases(hub, s), a), latest(hub, s, env, a.on), automated(hub, s)
    print(f"{len(cs)} case, trạng thái trên {where(env, a.on)}")
    for c in capped(cs, a):
        show(c, last, auto, a.full)


def warn_held(held, a):
    if held:
        print(f"GIỮ LẠI {len(held)} case tác động dữ liệu, phải hỏi người dùng xác nhận trước:")
        for c in capped(held, a):
            print(f"- {c['id']} [{('', 'tạo mới', 'sửa/xóa')[impact(c)]}] {c['title']}")


def c_plan(a, hub):
    s, p = resolve(hub, a.project)
    env, e = get_env(p, a.env)
    cs, held, last = pick(hub, s, env, e, a)
    auto = automated(hub, s)
    print(f"{s}/{where(env, a.on)}: {len(cs)} case cần chạy ({sum(c['id'] in auto for c in cs)} auto)")
    for c in capped(cs, a):
        # case chạy tay thì in luôn bước, khỏi phải tra lần nữa
        show(c, last, auto, c["id"] not in auto)
    warn_held(held, a)


def read_env(hub, s, env):
    f, out = pdir(hub, s) / f".env.{env}", {}
    if f.exists():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            m = re.match(r"\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*?)\s*$", line)
            if m:
                v = m.group(2)
                out[m.group(1)] = v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "'\"" else v
    return out


def reachable(url, insecure=False):
    """None nếu server có trả lời, ngược lại là lý do."""
    ctx = ssl._create_unverified_context() if insecure else None
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "qa-hub"}), timeout=10, context=ctx).close()
    except urllib.error.HTTPError as ex:  # 401/404/500 là app có trả lời; 502-504 là server phía sau đã chết
        return f"HTTP {ex.code}, server không sẵn sàng" if ex.code in (502, 503, 504) else None
    except ssl.SSLError:
        return None
    except (urllib.error.URLError, OSError) as ex:
        r = getattr(ex, "reason", ex)
        # kho chứng chỉ của Python khác của trình duyệt, nên để Playwright kết luận
        return None if isinstance(r, ssl.SSLError) else str(r)
    return None


def missing_vars(hub, s, env, e):
    have = read_env(hub, s, env)
    return [v for v in e.get("vars", []) if not (have.get(v) or os.environ.get(v))]


def ids_rx(ids):
    return r"\[(" + "|".join(sorted(ids)) + r")\]" if ids else ""


def c_run(a, hub):
    s, p = resolve(hub, a.project)
    env, e = get_env(p, a.env)
    cs, held, _ = pick(hub, s, env, e, a)
    facts, auto = spec_facts(hub, s), automated(hub, s)
    lying = [c for c in cs if not a.allow_write and impact(c) < 2 and facts.get(c["id"], (0, False))[1]]
    cs = [c for c in cs if c not in lying]
    todo, manual = [c for c in cs if c["id"] in auto], [c for c in cs if c["id"] not in auto]
    if todo:
        err = reachable(e["url"], e.get("insecure"))
        if err:
            die(f"không vào được {e['url']} ({err})." + (f" Cần VPN: {e['vpn']}." if e.get("vpn") else "") +
                " Chưa ghi kết quả nào.")
        npx = shutil.which("npx") or die("chưa có Node.js/npx")
        if not (hub / "node_modules").exists():
            die(f"chưa cài Playwright: cd {hub} && npm run setup")
        lack = missing_vars(hub, s, env, e)
        if lack:
            print(f"CẢNH BÁO: chưa điền biến {', '.join(lack)}; case cần chúng sẽ fail vì thiếu tài khoản, không phải do app")
        out = hub / f".pw-{os.getpid()}.json"
        # một spec có thể gắn nhiều id: chỉ cần một id chưa được phép thì cả spec không được chạy
        ok = {c["id"] for c in todo} | {c["id"] for c in load_cases(hub, s) if not needs_ok(c, e)}
        ok -= {c["id"] for c in lying}
        env_file = read_env(hub, s, env)
        ev = {**os.environ, **env_file, "QA_PROJECT": s, "QA_ENV": env, "QA_JSON": str(out),
              "QA_GREP": ids_rx({c["id"] for c in todo}), "QA_BLOCK": ids_rx(auto - ok),
              "QA_WRITES": ids_rx({c["id"] for c in load_cases(hub, s) if impact(c)}),
              "QA_ON": a.on or "", "QA_AUTH_DIR": str(pdir(hub, s) / ".auth"),
              "QA_UPDATE_SNAPSHOTS": "1" if a.update_snapshots else "0",
              "QA_ALLOW_WRITE": "1" if a.allow_write else "0"}
        secrets = [v for v in (*env_file.values(), *(os.environ.get(k, "") for k in e.get("vars", []))) if len(v) >= 6]
        try:
            r = subprocess.run([npx, "playwright", "test"], cwd=str(hub), env=ev, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
            rep = rjson(out)
        finally:
            if out.exists():
                out.unlink()
        if rep is None:
            die("Playwright không tạo báo cáo: " + clean(r.stdout[-1500:], secrets, 1500))
        if "Executable doesn't exist" in json.dumps(rep):
            die(f"chưa cài trình duyệt cho '{a.on or 'chromium'}'. Chạy trong {hub}: npm run setup"
                + (" -- firefox webkit" if a.on in ("firefox", "webkit", "iphone") else "") + ". Chưa ghi kết quả nào.")
        res = parse_pw(rep, {c["id"] for c in todo}, secrets)
        miss = [c["id"] for c in todo if c["id"] not in res]
        if res:
            save_run(hub, s, env, res, a.task, a.build, "playwright", a.on)
        print(f"{s}/{where(env, a.on)}: {counts([v['s'] for v in res.values()])}")
        for cid, v in capped([x for x in res.items() if x[1]["s"] not in ("pass", "skip")], a):
            print(f"- {cid} {v['s']}: {v.get('note', '-')}")
        if any("ERR_CERT" in v.get("note", "") or "certificate" in v.get("note", "") for v in res.values()):
            print(f"Lỗi chứng chỉ. Nếu server nội bộ dùng chứng chỉ tự ký: qa.py env {s} {env} --insecure yes")
        if miss:
            print(f"KHÔNG CÓ KẾT QUẢ: {', '.join(miss)}")
            print("  (spec gắn chung id với case chưa được phép chạy, hoặc tag @write/@change không khớp `writes`; xem `qa.py check`)")
            for x in rep.get("errors", [])[:3]:
                print("  " + clean(x.get("message", ""), secrets))
    else:
        print("Không có case auto nào trong phạm vi này.")
    if manual:
        print(f"CÒN {len(manual)} case chưa có spec: {', '.join(c['id'] for c in manual)}")
    if lying:
        print("KHÔNG CHẠY, spec gọi PUT/PATCH/DELETE nhưng case không khai `writes: true`: " + ", ".join(c["id"] for c in lying))
    warn_held(held, a)


# không tới được server thì chưa kiểm tra được gì, nên là blocked chứ không phải fail
INFRA_RE = r"ECONNREFUSED|ECONNRESET|ENOTFOUND|ETIMEDOUT|ERR_CONNECTION_|ERR_NAME_NOT_RESOLVED|ERR_INTERNET_DISCONNECTED|ERR_ADDRESS_UNREACHABLE|ERR_CERT_|self[- ]signed certificate|unable to verify the first certificate"


def clean(msg, secrets=(), limit=300):
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)
    for v in sorted(secrets, key=len, reverse=True):
        msg = msg.replace(v, "***")
    return re.sub(r"\s+", " ", msg).strip()[:limit]


def parse_pw(rep, ids, secrets=()):
    res, rank = {}, {"skip": 0, "pass": 1, "flaky": 2, "blocked": 3, "fail": 4}

    def walk(su, above=""):
        above += " " + su.get("title", "")
        for sp in su.get("specs", []):
            for t in sp.get("tests", []):
                st = {"expected": "pass", "unexpected": "fail", "flaky": "flaky"}.get(t.get("status"), "skip")
                v = {"s": st}
                if st in ("fail", "flaky"):
                    errs = [r.get("error") for r in t.get("results", []) if r.get("error")]
                    v["note"] = clean(errs[0].get("message", ""), secrets) if errs else "-"
                    if st == "fail" and errs and all(re.search(INFRA_RE, x.get("message", "")) for x in errs):
                        v["s"] = st = "blocked"
                for cid in re.findall(ID_RE, above + " " + sp["title"]):
                    if cid in ids and (cid not in res or rank[st] > rank[res[cid]["s"]]):
                        res[cid] = v
        for x in su.get("suites", []):
            walk(x, above)
    walk(rep)
    return res


def c_log(a, hub):
    s, p = resolve(hub, a.project)
    env, _ = get_env(p, a.env)
    known, res = {c["id"] for c in load_cases(hub, s)}, {}
    for r in a.result:
        m = re.match(r"([a-z0-9-]+)=(\w+)(?::(.*))?$", r, re.S)
        if not m or m.group(2) not in STATES:
            die(f"'{r}' sai. Dạng: login-01=pass hoặc login-02=fail:lý do ({'/'.join(STATES)})")
        if m.group(1) not in known:
            die(f"không có case {m.group(1)}, thêm bằng case-add trước")
        if m.group(2) in ("fail", "blocked", "flaky") and not m.group(3):
            die(f"{m.group(1)}: {m.group(2)} phải kèm lý do")
        res[m.group(1)] = {"s": m.group(2), **({"note": m.group(3).strip()[:300]} if m.group(3) else {})}
    save_run(hub, s, env, res, a.task, a.build, on=a.on)
    print(f"Đã ghi {s}/{where(env, a.on)}: {counts([v['s'] for v in res.values()])}")


SECRET_RE = [
    (r"-----BEGIN [A-Z ]*PRIVATE KEY", "khóa riêng"),
    (r"\beyJ[\w-]{10,}\.[\w-]{10,}\.", "JWT"),
    (r"\bAKIA[0-9A-Z]{16}\b", "khóa AWS"),
    (r"\bgh[pousr]_\w{30,}", "token GitHub"),
    (r"https?://[^\s/:@]+:[^\s/@$]+@", "mật khẩu trong URL"),
]
NAME = r"(?:password|passwd|pwd|mật khẩu|mat khau|secret|api[_-]?key|token)"
LIT = r"([\"'`])(?!\$|<|\*)[^\s\"'`]{6,}"
# trong code chỉ chuỗi viết thẳng mới đáng ngờ: `token = body.access_token` là bình thường
CODE_RE = [
    rf"(?i){NAME}[\w-]*[\"']?\s*[:=]\s*{LIT}",
    rf"(?i){NAME}.*\.(?:fill|type|pressSequentially)\(\s*{LIT}",
    rf"(?i)\.(?:fill|type)\(\s*([\"'`])[^\"'`]*{NAME}.*?,\s*{LIT}",
]
TEXT_RE = rf"(?i){NAME}[\"']?\s*[:=]\s*[\"']?(?![$<({{*\[]|process\.)[^\s\"',;]{{6,}}"
CODE = (".js", ".ts", ".mjs", ".py")
ALLOW = "qa-ok"  # đánh dấu dòng chứa mật khẩu giả, ví dụ case nhập sai mật khẩu


def suspicious(line, code):
    line = unicodedata.normalize("NFC", line)
    for rx, why in SECRET_RE:
        if re.search(rx, line):
            return why
    if ALLOW not in line and any(re.search(rx, line) for rx in (CODE_RE if code else [TEXT_RE])):
        return "có vẻ là mật khẩu/token"
    return None


def known_secrets(hub):
    """Giá trị bí mật thật trong các file .env.*, để bắt chính xác nếu chúng lọt ra file khác."""
    vals = set()
    for f in (hub / "projects").glob("*/.env.*"):
        for k, v in read_env(hub, f.parent.name, f.name[5:]).items():
            if len(v) >= 6 and re.search(r"(?i)pass|pwd|secret|token|key", k):
                vals.add(v)
    return vals


def hub_files(hub):
    for root, ds, fs in os.walk(hub):
        ds[:] = [d for d in ds if d not in SECRET_DIRS]
        for n in fs:
            if not n.startswith((".env", ".pw-")) and not n.endswith(".zip") and n != ".DS_Store":
                yield Path(root) / n


def scan(hub):
    bad, known = [], known_secrets(hub)
    for f in hub_files(hub):
        if f.name == "package-lock.json" or f.stat().st_size > 2_000_000:
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            why = "trùng giá trị trong .env" if any(v in line for v in known) else suspicious(line, f.suffix in CODE)
            if why:
                bad.append(f"{f.relative_to(hub)}:{i} {why}")
    return bad


def guard(hub):
    bad = scan(hub)
    if bad:
        die("dừng, nghi có bí mật (thay bằng tên biến $TEN_BIEN):\n  " + "\n  ".join(bad[:10]))


def c_check(a, hub):
    guard(hub)
    bad = template_problems(hub) if is_template(hub) else []
    if bad:
        die("template chưa sẵn sàng để push, xem CLAUDE.md:\n  " + "\n  ".join(bad))
    for f in (hub / "projects").glob("*/features/*/card.md"):
        n = len(f.read_text(encoding="utf-8").splitlines())
        if n > 80:
            print(f"card dài {n} dòng, nên rút gọn: {f.relative_to(hub)}")
    for s in projects(hub):
        cases, facts = {c["id"]: c for c in load_cases(hub, s)}, spec_facts(hub, s)
        for cid in sorted(set(cases) & set(facts)):
            tag, mut = facts[cid]
            names = ("(không tag)", "@write", "@change")
            if tag != impact(cases[cid]):
                print(f"{s}: {cid} khai writes cần tag {names[impact(cases[cid])]} nhưng spec có {names[tag]}")
            if mut and impact(cases[cid]) < 2:
                print(f"{s}: {cid} gọi PUT/PATCH/DELETE nhưng không khai writes: true")
        lost = automated(hub, s) - set(cases)
        if lost:
            print(f"{s}: spec trỏ tới case không tồn tại: {', '.join(sorted(lost))}")
    print("Đã kiểm tra: không thấy bí mật.")


# ---------- template ----------
def skill_dir(hub):
    return hub / ".claude" / "skills" / ASSETS.parent.name


def template(hub):
    return rjson(skill_dir(hub) / "template.json") or rjson(ASSETS.parent / "template.json") or die("thiếu template.json")


def ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def same_repo(a, b):
    """So sánh địa chỉ git, coi https và ssh như nhau."""
    norm = lambda u: re.sub(r"^(?:\w+://)?(?:[^@/]+@)?", "", u.strip()).replace(":", "/").rstrip("/").lower()
    cut = lambda u: u[:-4] if u.endswith(".git") else u
    return cut(norm(a)) == cut(norm(b))


def is_template(hub):
    r = subprocess.run(["git", "-C", str(hub), "remote", "get-url", "--push", "origin"], stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode == 0 and same_repo(r.stdout, template(hub)["repo"])


def tell_new_version(hub):
    """Chỉ là lời nhắc: mất mạng hay không đọc được thì bỏ qua, không làm hỏng việc đang làm."""
    try:
        t = template(hub)
        req = urllib.request.Request(t["latest"], headers={"User-Agent": "qa-autotest"})
        with urllib.request.urlopen(req, timeout=5) as r:
            new = json.loads(r.read(10_000))["version"]
        if ver(new) > ver(t["version"]):
            print(f"CÓ BẢN MỚI của template: {t['version']} -> {new}. Xem: qa.py upgrade --check")
    except (OSError, ValueError, KeyError, TypeError):
        pass


def text(p):
    return p.read_bytes().replace(b"\r\n", b"\n") if p.exists() else None


def template_problems(hub):
    """Những việc người bảo trì template hay quên; bỏ sót thì các hub không được báo có bản mới."""
    name, out = ASSETS.parent.name, []
    cur, skill = template(hub)["version"], skill_dir(hub)
    for src, dst in HUB_FILES:
        if text(skill / "assets" / "hub" / src) != text(hub / dst):
            out.append(f"{dst} khác bản mẫu trong assets/hub/{src}")
    for pat, most in BUDGET.items():
        for f in sorted(skill.glob(pat)):
            n = len(f.read_text(encoding="utf-8"))
            if n > most:
                out.append(f"{f.relative_to(skill)} dài {n} ký tự, tối đa {most}: rút gọn hoặc tách phần ít dùng ra references/")
    log = text(skill / "CHANGELOG.md") or b""
    if not re.search(rf"(?m)^## {re.escape(cur)}\s*$", log.decode("utf-8")):
        out.append(f"CHANGELOG.md chưa có mục '## {cur}'")

    def git(*x):
        return subprocess.run(["git", "-C", str(hub), *x], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
    core = [f".claude/skills/{name}", *(d for _, d in HUB_FILES)]
    old = git("show", f"origin/main:.claude/skills/{name}/template.json")
    if old.returncode == 0:
        changed = git("diff", "--name-only", "origin/main", "--", *core).stdout + git("ls-files", "-o", "--exclude-standard", "--", *core).stdout
        if changed.strip() and ver(cur) <= ver(json.loads(old.stdout)["version"]):
            out.append(f"đã sửa template nhưng chưa tăng version trong template.json (đang là {cur})")
    return out


def c_upgrade(a, hub):
    if is_template(hub):
        die("đây chính là repo template, không cần upgrade")
    cur, tmp = template(hub), Path(tempfile.mkdtemp())
    try:
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--", cur["repo"], str(tmp / "t")], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        if r.returncode:
            die("không tải được template: " + r.stdout.strip()[-400:])
        src, dst = skill_dir(tmp / "t"), skill_dir(hub)
        new = rjson(src / "template.json")
        if not new or not (src / "scripts" / "qa.py").exists():
            die("template tải về không hợp lệ")
        if ver(new["version"]) <= ver(cur["version"]):
            return print(f"Đang dùng bản mới nhất ({cur['version']}).")
        print(f"Template {cur['version']} -> {new['version']}")
        log = src / "CHANGELOG.md"
        for part in re.split(r"(?m)^## ", log.read_text(encoding="utf-8"))[1:] if log.exists() else []:
            if ver(part.split("\n")[0]) > ver(cur["version"]):
                print("\n" + part.strip())
        if a.check:
            return print("\nChưa thay đổi gì. Cập nhật: qa.py upgrade")
        paths = [".claude", *(d for _, d in HUB_FILES if not d.startswith(".claude"))]
        st = subprocess.run(["git", "-C", str(hub), "status", "--porcelain", "--", *paths], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, encoding="utf-8")
        if st.returncode or st.stdout.strip():
            die("skill hoặc file cấu hình có thay đổi chưa commit (hoặc hub chưa có git). Chạy qa.py sync trước để còn quay lại được")
        # file cấu hình chỉ thay khi người dùng chưa sửa so với bản mẫu cũ
        done, kept = [], []
        for name, out in HUB_FILES:
            old, now, nxt = text(dst / "assets" / "hub" / name), text(hub / out), text(src / "assets" / "hub" / name)
            if nxt is None or now == nxt or (old == nxt and now is not None):
                continue
            if now is None or now == old:
                (hub / out).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src / "assets" / "hub" / name, hub / out)
                done.append(out)
            else:
                kept.append(out)
        fresh, gone = dst.with_name(".qa-new"), dst.with_name(".qa-old")
        for d in (fresh, gone):
            shutil.rmtree(d, ignore_errors=True)
        shutil.copytree(src, fresh, ignore=shutil.ignore_patterns("__pycache__"))
        if dst.exists():
            os.replace(dst, gone)
        os.replace(fresh, dst)
        shutil.rmtree(gone, ignore_errors=True)
        print("\nĐã cập nhật skill" + (" và " + ", ".join(done) if done else "") + ". Thư mục projects/ không bị đụng tới.")
        if kept:
            print(f"GIỮ NGUYÊN vì bạn đã sửa, cần gộp tay: {', '.join(kept)} (bản mới ở {dst / 'assets' / 'hub'})")
        print("Tiếp theo: " + ("npm run setup, " if "package.json" in done + kept else "") + "xem git diff, qa.py sync, rồi mở chat mới.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def c_sync(a, hub):
    if not (hub / ".git").exists():
        die("hub chưa phải git repo")
    if projects(hub) and is_template(hub):
        die("origin đang là repo template (public), không được đẩy dữ liệu dự án lên đó. Tạo repo PRIVATE riêng rồi chạy:\n"
            "  git remote set-url origin <link repo private>")
    if is_template(hub):
        bad = template_problems(hub)
        if bad:
            die("chưa thể đẩy template, xem CLAUDE.md:\n  " + "\n  ".join(bad))
    else:
        tell_new_version(hub)
    guard(hub)

    def git(*x, ok=False):
        r = subprocess.run(["git", "-C", str(hub), *x], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           encoding="utf-8", errors="replace")
        if r.returncode and not ok:
            die(f"git {x[0]}: {r.stdout.strip()[-600:]}")
        return r
    git("add", "-A")
    if git("diff", "--cached", "--quiet", ok=True).returncode:
        git("commit", "-q", "-m", f"qa: cập nhật {dt.datetime.now():%Y-%m-%d %H:%M}")
    if "origin" not in git("remote").stdout.split():
        print("Đã commit trên máy này. Chưa có remote nên chưa đồng bộ sang máy khác.")
        return
    br = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if git("ls-remote", "--heads", "origin", br).stdout.strip():
        r = git("pull", "--rebase", "-q", "origin", br, ok=True)
        if r.returncode:
            git("rebase", "--abort", ok=True)
            die("xung đột khi pull, đã hoàn tác rebase, dữ liệu máy này còn nguyên. Cần gộp tay:\n" + r.stdout[-600:])
    git("push", "-q", "-u", "origin", br)
    print("Đã đồng bộ.")


def c_pack(a, hub):
    guard(hub)
    out = Path(a.out or f"qa-hub-{dt.date.today():%Y%m%d}.zip").resolve()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in hub_files(hub):
            z.write(f, Path("qa-hub") / f.relative_to(hub))
    print(f"{out} (không gồm .env, .auth)")


def main():
    for st in (sys.stdout, sys.stderr, sys.stdin):
        if hasattr(st, "reconfigure"):  # Windows mặc định không phải UTF-8
            st.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Quản lý hub test")
    ap.add_argument("--hub")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, help_, *pos):
        c = sub.add_parser(name, help=help_)
        c.set_defaults(fn=fn)
        for x in pos:
            c.add_argument(x.rstrip("?"), nargs="?" if x.endswith("?") else None)
        return c

    def on(c):
        c.add_argument("--on", choices=VARIANTS, help="thiết bị/trình duyệt khác; kết quả lưu riêng. Mặc định: Chromium desktop")

    def filt(c, more=True):
        c.add_argument("--feature")
        c.add_argument("--task")
        c.add_argument("--type", choices=TYPES)
        c.add_argument("--limit", type=int, default=LIMIT, help="số mục tối đa mỗi danh sách, 0 là in hết")
        if more:
            on(c)
            c.add_argument("--id", action="append", help="chỉ case này, lặp lại được")
            c.add_argument("--pri", help="P1/P2/P3")
            c.add_argument("--failed", action="store_true", help="chỉ case fail/flaky/blocked")
            c.add_argument("--all", action="store_true")
            c.add_argument("--allow-write", action="store_true", help="chạy case bị giữ lại, chỉ sau khi người dùng xác nhận")

    c = cmd("init", None, "tạo hub, hoặc lấy hub từ git")
    c.add_argument("--path")
    c.add_argument("--clone")
    cmd("list", c_list, "liệt kê dự án")
    c = cmd("project", c_project, "thêm/sửa dự án", "slug")
    c.add_argument("--alias", action="append")
    c.add_argument("--rule", action="append", help="dặn dò lâu dài của người dùng cho dự án này")
    for x in ("--name", "--repo", "--stack", "--note", "--default-env"):
        c.add_argument(x)
    c = cmd("env", c_env, "thêm/sửa môi trường", "project", "env")
    c.add_argument("--kind", choices=("dev", "uat", "prod"))
    c.add_argument("--insecure", choices=("yes", "no"), help="bỏ qua lỗi chứng chỉ (server nội bộ tự ký)")
    for x in ("--url", "--vpn", "--note", "--vars"):
        c.add_argument(x)
    filt(cmd("brief", c_brief, "tóm tắt để bắt đầu", "project", "env?"), False)
    c = cmd("handoff", c_handoff, "lưu/xem việc đang dở để chat khác làm tiếp", "project")
    for x in ("--env", "--task", "--doing", "--next", "--ask"):
        c.add_argument(x)
    c.add_argument("--done", action="store_true", help="việc đã xong, xóa trạng thái dở")
    cmd("feature", c_feature, "tạo/tìm card tính năng", "project", "feature").add_argument("--name")
    cmd("task", c_task, "tạo/tìm file yêu cầu", "project", "task")
    cmd("case-add", c_case_add, "thêm/sửa case (JSON từ stdin)", "project", "feature").add_argument("--file")
    c = cmd("cases", c_cases, "liệt kê case", "project", "env?")
    filt(c, False)
    on(c)
    c.add_argument("--full", action="store_true")
    filt(cmd("plan", c_plan, "case nào cần chạy", "project", "env?"))
    c = cmd("run", c_run, "chạy Playwright và ghi kết quả", "project", "env?")
    filt(c)
    c.add_argument("--build")
    c.add_argument("--update-snapshots", action="store_true", help="tạo/cập nhật ảnh chuẩn, chỉ khi người dùng đồng ý giao diện mới")
    c = cmd("log", c_log, "ghi kết quả chạy tay", "project", "env")
    on(c)
    c.add_argument("--result", action="append", required=True)
    c.add_argument("--task")
    c.add_argument("--build")
    cmd("check", c_check, "soát bí mật, card dài, spec mồ côi")
    cmd("sync", c_sync, "commit, pull, push")
    cmd("upgrade", c_upgrade, "lấy bản mới của skill từ template").add_argument("--check", action="store_true", help="chỉ xem có gì mới")
    cmd("pack", c_pack, "nén hub để mang đi").add_argument("--out")
    a = ap.parse_args()
    c_init(a) if a.cmd == "init" else a.fn(a, find_hub(a.hub))


if __name__ == "__main__":
    main()
