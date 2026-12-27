#!/usr/bin/env python3
"""Test cho qa.py. Chạy: python3 test_qa.py. Phần Playwright tự bỏ qua nếu hub chưa `npm run setup`."""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading, unittest
from pathlib import Path

QA = Path(__file__).resolve().parent / "qa.py"
ASSETS = QA.parent.parent / "assets" / "hub"
ROOT = QA.parents[4]
MODULES = Path(os.environ.get("QA_NODE_MODULES", ROOT / "node_modules"))
FAKE = "Super" + "Secret123"


class Server:
    def __init__(self, status=200):
        self.hits, me = [], self

        class H(http.server.BaseHTTPRequestHandler):
            def reply(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                me.hits.append(f"{self.command} {self.path}")
                code = 500 if self.path == "/boom" else status
                body = b"<!doctype html><html lang=vi><title>QA</title><main><h1>Xin chao</h1></main></html>"
                self.send_response(code)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_GET = do_POST = do_DELETE = reply

            def log_message(self, *a):
                pass
        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.s.server_port}"
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def close(self):
        self.s.shutdown()
        self.s.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.hub = self.tmp / "hub"
        (self.hub / "projects").mkdir(parents=True)
        (self.hub / ".qa-hub").touch()
        shutil.copyfile(ASSETS / "playwright.config.js", self.hub / "playwright.config.js")

    def qa(self, *a, ok=True, stdin=None):
        r = subprocess.run([sys.executable, str(QA), "--hub", str(self.hub), *a], input=stdin, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", env={**os.environ, "HOME": str(self.tmp), "USERPROFILE": str(self.tmp),
                           "PLAYWRIGHT_BROWSERS_PATH": BROWSERS, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(r.returncode == 0, ok, r.stdout)
        return r.stdout

    def shop(self, url="https://uat.example.com", cases=(), spec=None, env="uat"):
        self.qa("project", "shop", "--name", "Shop")
        self.qa("env", "shop", env, "--url", url)
        if cases:
            self.qa("case-add", "shop", "login", stdin=json.dumps([{"title": "t", "expect": "e", **c} for c in cases]))
        if spec:
            self.spec(spec)

    def spec(self, body, name="login.spec.js"):
        f = self.hub / "projects/shop/specs" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("const { test, expect } = require('@playwright/test');\n" + body, encoding="utf-8")


def browsers():
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        return os.environ["PLAYWRIGHT_BROWSERS_PATH"]
    home = Path.home()
    return str(home / "Library/Caches/ms-playwright" if sys.platform == "darwin" else
               Path(os.environ.get("LOCALAPPDATA", home)) / "ms-playwright" if os.name == "nt" else home / ".cache/ms-playwright")


BROWSERS = browsers()


class Hub(Base):
    def test_handoff_partial_update_keeps_rest(self):
        self.shop()
        self.assertIn("thêm --doing", self.qa("handoff", "shop", "--ask", "x", ok=False))
        self.qa("handoff", "shop", "--doing", "A", "--next", "B")
        self.qa("handoff", "shop", "--ask", "CHO")
        out = self.qa("handoff", "shop")
        for x in ("A", "tiếp theo: B", "chờ người dùng: CHO"):
            self.assertIn(x, out)
        self.qa("handoff", "shop", "--done")
        self.assertIn("Không có việc dở", self.qa("handoff", "shop"))

    def test_secret_scan(self):
        self.shop()
        bad = [f"await page.getByLabel('Mật khẩu').fill('{FAKE}');", f"await page.fill('#password', '{FAKE}');",  # qa-ok
               f"const x = {{ password: '{FAKE}' }};", f"const apiKey = \"{FAKE}\";"]  # qa-ok
        good = ["const token = body.access_token;", "const token = await getToken(page);", "x.fill(process.env.SHOP_PASS);",
                "await page.getByLabel('Mật khẩu').fill(process.env.SHOP_PASS);",
                f"await page.getByLabel('Mật khẩu').fill('{FAKE}'); // qa-ok", "await page.getByLabel('Email').fill('qa@example.com');"]
        for x in bad:
            with self.subTest(x):
                self.spec(x)
                self.assertIn("mật khẩu/token", self.qa("check", ok=False))
        for x in good:
            with self.subTest(x):
                self.spec(x)
                self.qa("check")

    def test_real_env_value_is_caught_even_when_marked(self):
        self.shop()
        (self.hub / "projects/shop/.env.uat").write_text(f"SHOP_PASS={FAKE}\nSHOP_USER=example\n", encoding="utf-8")
        self.spec(f"// {FAKE} qa-ok")
        out = self.qa("check", ok=False)
        self.assertIn("trùng giá trị", out)
        self.assertNotIn(FAKE, out)

    def test_write_guard(self):
        self.shop(cases=[{"writes": False}, {"writes": "create"}, {"writes": True}, {}])
        self.qa("env", "shop", "prod", "--url", "https://example.com")
        self.assertIn("2 case cần chạy", self.qa("plan", "shop", "uat", "--all"))
        self.assertIn("1 case cần chạy", self.qa("plan", "shop", "prod", "--all"))
        self.qa("plan", "shop", "uat", "--allow-write", ok=False)

    def test_prod_is_never_implicit(self):
        self.shop(env="prod")
        self.qa("project", "shop", "--default-env", "prod")
        self.assertIn("mặc định là prod", self.qa("plan", "shop", ok=False))
        self.qa("plan", "shop", "prod")

    def test_variant_results_are_separate(self):
        self.shop(cases=[{"writes": False}])
        self.qa("log", "shop", "uat", "--result", "login-01=pass")
        self.qa("log", "shop", "uat", "--on", "mobile", "--result", "login-01=fail:vỡ layout")
        self.assertIn("[pass]", self.qa("cases", "shop", "uat"))
        self.assertIn("[fail]", self.qa("cases", "shop", "uat", "--on", "mobile"))
        self.assertIn("trên mobile: 1 fail", self.qa("brief", "shop", "uat"))

    def test_type_filter(self):
        self.shop(cases=[{"writes": False}, {"writes": False, "type": "api"}])
        self.assertIn("1 case cần chạy", self.qa("plan", "shop", "--type", "api"))
        self.qa("case-add", "shop", "login", stdin='[{"title":"t","expect":"e","type":"la"}]', ok=False)

    def test_check_reports_mismatch(self):
        self.shop(cases=[{"writes": True}, {"writes": False}],
                  spec="test('[login-01] xoa', async () => {});\ntest('[login-02] x', async ({ request }) => { await request.delete('/a'); });")
        out = self.qa("check")
        self.assertIn("login-01 khai writes cần tag @change", out)
        self.assertIn("login-02 gọi PUT/PATCH/DELETE", out)

    def git(self, d, *a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(d), *a], check=True, stdout=subprocess.DEVNULL)

    def make_hub_and_template(self):
        """Template giả trên đĩa ở bản 9.0.0, hub đang ở bản hiện tại."""
        tpl, name = self.tmp / "tpl", ".claude/skills/qa-autotest"
        shutil.copytree(QA.parent.parent, tpl / name, ignore=shutil.ignore_patterns("__pycache__"))
        meta = json.loads((tpl / name / "template.json").read_text(encoding="utf-8"))
        meta.update(repo=str(tpl), latest=(tpl / name / "template.json").as_uri())
        for d in (tpl, self.hub):
            shutil.copytree(tpl / name, d / name, dirs_exist_ok=True) if d != tpl else None
            (d / name / "template.json").write_text(json.dumps(meta), encoding="utf-8")
        for a, b in (("README.md", "README.md"), ("package.json", "package.json")):
            shutil.copyfile(ASSETS / a, self.hub / b)
        (tpl / name / "template.json").write_text(json.dumps({**meta, "version": "9.0.0"}), encoding="utf-8")
        (tpl / name / "CHANGELOG.md").write_text("# x\n\n## 9.0.0\n- MUC MOI\n\n## 0.0.1\n- MUC CU\n", encoding="utf-8")
        for f in ("README.md", "package.json"):
            (tpl / name / "assets/hub" / f).write_text("BAN MOI", encoding="utf-8")
        (self.hub / "README.md").write_text("TOI TU SUA", encoding="utf-8")
        for d in (tpl, self.hub):
            self.git(d, "init", "-q")
            self.git(d, "add", "-A")
            self.git(d, "commit", "-q", "-m", "x")
        return tpl, self.hub / name

    def test_upgrade(self):
        self.shop(cases=[{"writes": False}])
        tpl, skill = self.make_hub_and_template()
        before = (self.hub / "projects/shop/project.json").read_bytes()
        out = self.qa("upgrade", "--check")
        self.assertIn("MUC MOI", out)
        self.assertNotIn("MUC CU", out)
        self.assertNotIn("9.0.0", (skill / "template.json").read_text(encoding="utf-8"))
        (skill / "SKILL.md").write_text("sua do", encoding="utf-8")
        self.assertIn("chưa commit", self.qa("upgrade", ok=False))
        self.git(self.hub, "checkout", "-q", "--", ".")
        out = self.qa("upgrade")
        self.assertIn("cần gộp tay: README.md", out)
        self.assertEqual((self.hub / "README.md").read_text(encoding="utf-8"), "TOI TU SUA")
        self.assertEqual((self.hub / "package.json").read_text(encoding="utf-8"), "BAN MOI")
        self.assertIn("9.0.0", (skill / "template.json").read_text(encoding="utf-8"))
        self.assertEqual((self.hub / "projects/shop/project.json").read_bytes(), before)
        self.assertEqual([p.name for p in skill.parent.iterdir()], ["qa-autotest"])
        self.assertIn("mới nhất", self.qa("upgrade"))

    def test_sync_announces_new_version(self):
        self.make_hub_and_template()
        self.assertIn("CÓ BẢN MỚI", self.qa("sync"))

    def test_sync_refuses_project_data_on_template(self):
        self.shop()
        self.git(self.hub, "init", "-q")
        repo = json.loads((QA.parent.parent / "template.json").read_text(encoding="utf-8"))["repo"]
        ssh = repo.replace("https://github.com/", "git@github.com:")
        self.git(self.hub, "remote", "add", "origin", ssh)
        for url in (ssh, repo, repo[:-4], repo.replace("https://", "https://someone@")):
            self.git(self.hub, "remote", "set-url", "origin", url)
            self.assertIn("repo template", self.qa("sync", ok=False))
        self.assertIn("chính là repo template", self.qa("upgrade", ok=False))

    def test_long_lists_are_capped_and_say_so(self):
        self.shop(cases=[{"writes": False}] * 35 + [{"writes": True}] * 32)
        out = self.qa("plan", "shop", "--all")
        self.assertIn("35 case cần chạy", out)
        self.assertIn("còn 5 mục chưa in", out)
        self.assertIn("GIỮ LẠI 32 case", out)
        self.assertIn("còn 2 mục chưa in", out)
        self.assertIn("login-67", self.qa("plan", "shop", "--all", "--limit", "0"))
        self.assertNotIn("chưa in", self.qa("cases", "shop", "--limit", "0"))

    def test_template_release_rules(self):
        name = ".claude/skills/qa-autotest"
        skill, bare = self.hub / name, self.tmp / "origin.git"
        shutil.copytree(QA.parent.parent, skill, ignore=shutil.ignore_patterns("__pycache__"))
        for a, b in (("README.md",) * 2, ("package.json",) * 2, ("mcp.json", ".mcp.json"), ("gitignore", ".gitignore"),
                     ("settings.json", ".claude/settings.json")):
            shutil.copyfile(ASSETS / a, self.hub / b)
        meta = json.loads((skill / "template.json").read_text(encoding="utf-8"))
        meta["repo"] = str(bare)

        def release(v):
            (skill / "template.json").write_text(json.dumps({**meta, "version": v}), encoding="utf-8")
        release(meta["version"])
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        self.git(self.hub, "init", "-q", "-b", "main")
        for k, v in (("user.name", "t"), ("user.email", "t@example.com")):
            self.git(self.hub, "config", k, v)
        self.git(self.hub, "remote", "add", "origin", str(bare))
        self.qa("sync")
        self.qa("check")
        (skill / "references/new.md").write_text("x", encoding="utf-8")
        self.assertIn("chưa tăng version", self.qa("check", ok=False))
        self.assertIn("chưa tăng version", self.qa("sync", ok=False))
        release("99.0.0")
        self.assertIn("chưa có mục '## 99.0.0'", self.qa("check", ok=False))
        with open(skill / "CHANGELOG.md", "a", encoding="utf-8") as f:
            f.write("\n## 99.0.0\n- x\n")
        (self.hub / "README.md").write_text("lech", encoding="utf-8")
        self.assertIn("README.md khác bản mẫu", self.qa("check", ok=False))
        shutil.copyfile(ASSETS / "README.md", self.hub / "README.md")
        skill_md = skill / "SKILL.md"
        keep = skill_md.read_text(encoding="utf-8")
        skill_md.write_text(keep + "x" * 11000, encoding="utf-8")
        self.assertIn("rút gọn", self.qa("check", ok=False))
        skill_md.write_text(keep, encoding="utf-8")
        self.qa("check")
        self.assertIn("Đã đồng bộ", self.qa("sync"))

    def test_init_creates_full_hub(self):
        new = self.tmp / "new"
        self.qa("init", "--path", str(new))
        for x in (".claude/settings.json", ".claude/skills/qa-autotest/SKILL.md", ".mcp.json", ".gitignore", "package.json"):
            self.assertTrue((new / x).exists(), x)

    @unittest.skipUnless((ROOT / ".qa-hub").exists(), "không nằm trong hub")
    def test_templates_match_hub(self):
        for a, b in (("README.md",) * 2, ("package.json",) * 2, ("playwright.config.js",) * 2, ("mcp.json", ".mcp.json"),
                     ("gitignore", ".gitignore"), ("settings.json", ".claude/settings.json")):
            self.assertEqual((ASSETS / a).read_bytes(), (ROOT / b).read_bytes(), b)


@unittest.skipUnless((MODULES / "@playwright/test").exists(), "chưa npm run setup")
class Run(Base):
    def setUp(self):
        super().setUp()
        os.symlink(MODULES, self.hub / "node_modules", target_is_directory=True)

    def serve(self, status=200):
        s = Server(status)
        self.addCleanup(s.close)
        return s

    def test_held_id_blocks_shared_spec(self):
        s = self.serve()
        self.shop(s.url, [{"writes": False}, {"writes": True}, {"writes": False}],
                  "test('[login-01] [login-02] chung', async ({ request }) => { await request.post('/bad'); });\n"
                  "test('[login-03] doc', async ({ request }) => { expect((await request.get('/')).status()).toBe(200); });")
        out = self.qa("run", "shop", "uat")
        self.assertIn("1 pass", out)
        self.assertIn("KHÔNG CÓ KẾT QUẢ: login-01", out)
        self.assertNotIn("POST /bad", s.hits)
        self.qa("run", "shop", "uat", "--id", "login-02", "--allow-write")
        self.assertEqual(s.hits.count("POST /bad"), 1)

    def test_writes_run_once_reads_retry(self):
        s = self.serve()
        self.shop(s.url, [{"writes": "create"}, {"writes": "create"}, {"writes": False}],
                  "test('[login-01] a @write', async ({ request }) => { expect((await request.post('/a')).status()).toBe(201); });\n"
                  "test('[login-02] b khong tag', async ({ request }) => { expect((await request.post('/b')).status()).toBe(201); });\n"
                  "test('[login-03] c', async ({ request }) => { expect((await request.get('/boom')).status()).toBe(200); });")
        self.assertIn("3 fail", self.qa("run", "shop", "uat"))
        self.assertEqual([s.hits.count(x) for x in ("POST /a", "POST /b", "GET /boom")], [1, 1, 2])

    def test_mislabelled_delete_is_not_run(self):
        s = self.serve()
        self.shop(s.url, [{"writes": False}], "test('[login-01] x', async ({ request }) => { await request.delete('/x'); });")
        self.assertIn("KHÔNG CHẠY", self.qa("run", "shop", "uat"))
        self.assertNotIn("DELETE /x", s.hits)

    def test_dead_server_records_nothing(self):
        s = self.serve(503)
        self.shop(s.url, [{"writes": False}], "test('[login-01] x', async () => {});")
        self.assertIn("HTTP 503", self.qa("run", "shop", "uat", ok=False))
        self.assertFalse((self.hub / "projects/shop/runs").exists())

    def test_connection_error_is_blocked(self):
        s = self.serve()
        self.shop(s.url, [{"writes": False}], "test('[login-01] x', async ({ request }) => { await request.get('http://127.0.0.1:1/'); });")
        self.assertIn("1 blocked", self.qa("run", "shop", "uat"))

    def test_id_in_describe(self):
        s = self.serve()
        self.shop(s.url, [{"writes": False}], "test.describe('[login-01] nhom', () => { test('con', async () => {}); });")
        self.assertIn("1 pass", self.qa("run", "shop", "uat"))

    @unittest.skipUnless(list(Path(BROWSERS).glob("chromium*")), "chưa cài Chromium")
    def test_browser_mobile_a11y_visual(self):
        s = self.serve()
        self.shop(s.url, [{"writes": False}, {"writes": False, "type": "a11y"}, {"writes": False, "type": "visual"}],
                  "const { AxeBuilder } = require('@axe-core/playwright');\n"
                  "test('[login-01] mobile', async ({ page, isMobile }) => { await page.goto('/'); expect(isMobile).toBe(true); });\n"
                  "test('[login-02] axe', async ({ page }) => { await page.goto('/'); const r = await new AxeBuilder({ page }).analyze();"
                  " expect(r.violations.filter(v => v.impact === 'critical')).toEqual([]); });\n"
                  "test('[login-03] anh', async ({ page }) => { await page.goto('/'); await expect(page).toHaveScreenshot('h.png'); });")
        self.assertIn("1 pass", self.qa("run", "shop", "uat", "--on", "mobile", "--id", "login-01"))
        self.assertIn("1 pass", self.qa("run", "shop", "uat", "--type", "a11y"))
        self.assertIn("1 fail", self.qa("run", "shop", "uat", "--type", "visual"))
        self.assertIn("1 pass", self.qa("run", "shop", "uat", "--type", "visual", "--update-snapshots"))
        self.assertIn("1 pass", self.qa("run", "shop", "uat", "--type", "visual"))
        self.assertTrue(list((self.hub / "projects/shop/snapshots").rglob("h.png")))


if __name__ == "__main__":
    unittest.main()
