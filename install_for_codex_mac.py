#!/usr/bin/env python3
"""One-click portable installer for Apple Silicon Mac + Codex."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def export_mac_certs(runtime_dir: Path) -> dict[str, str]:
    """Export trusted macOS keychain roots while preserving strict TLS verification."""
    runtime_dir.mkdir(parents=True, exist_ok=True)
    cert = runtime_dir / "mac-ca.pem"
    chunks = []
    for keychain in (
        "/System/Library/Keychains/SystemRootCertificates.keychain",
        "/Library/Keychains/System.keychain",
        None,
    ):
        cmd = ["/usr/bin/security", "find-certificate", "-a", "-p"]
        if keychain:
            cmd.append(keychain)
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if b"BEGIN CERTIFICATE" in res.stdout:
            chunks.append(res.stdout)
    if not chunks:
        raise RuntimeError("未能读取 macOS 系统可信证书，安装已中止（不关闭 HTTPS 验证）。")
    cert.write_bytes(b"\n".join(chunks))
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    for key in ("SSL_CERT_FILE", "PIP_CERT", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS"):
        env[key] = str(cert)
    return env


def unpack_bundle_parts_if_needed() -> bool:
    """When cloned from GitHub, reassemble split archive parts into data/ and local_data/."""
    parts_dir = ROOT / "bundle_parts"
    manifest_file = parts_dir / "BUNDLE_MANIFEST.json"
    library_ok = (ROOT / "data/library/zhongxiacheng_lyrics_library.jsonl").is_file()
    semantic_ok = (ROOT / "local_data/lyric-tools/semantic/passages.sqlite").is_file()
    rhyme_ok = (ROOT / "local_data/lyric-tools/rhyme/phrases.sqlite").is_file()
    if library_ok and semantic_ok and rhyme_ok:
        return False
    if not manifest_file.is_file():
        raise RuntimeError(
            "未找到主库/模型文件，且缺少 bundle_parts/BUNDLE_MANIFEST.json；请确认是否下载完整。"
        )
    print("检测到分卷数据包（GitHub 同步模式），正在校验分片并恢复完整主库与离线模型…", flush=True)
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    with tempfile.NamedTemporaryFile(dir=parts_dir, suffix=".zip", delete=False) as tmp:
        tmp_zip = Path(tmp.name)
    try:
        total_hasher = hashlib.sha256()
        with tmp_zip.open("wb") as out:
            for item in manifest["parts"]:
                part_path = parts_dir / item["name"]
                if not part_path.is_file():
                    raise RuntimeError(f"缺少分卷文件：{item['name']}")
                data = part_path.read_bytes()
                if hashlib.sha256(data).hexdigest() != item["sha256"]:
                    raise RuntimeError(f"分卷文件校验损坏：{item['name']}")
                total_hasher.update(data)
                out.write(data)
        if total_hasher.hexdigest() != manifest["archive_sha256"]:
            raise RuntimeError("合并后的完整数据包 SHA256 校验失败，请重新拉取仓库。")
        with zipfile.ZipFile(tmp_zip) as zf:
            for member in zf.infolist():
                target = (ROOT / member.filename).resolve()
                if ROOT.resolve() not in target.parents and target != ROOT.resolve():
                    raise RuntimeError(f"压缩包包含非法路径：{member.filename}")
            if zf.testzip() is not None:
                raise RuntimeError("数据包 CRC 校验异常。")
            zf.extractall(ROOT)
        print("完整主库与离线工具包已恢复完毕。", flush=True)
        return True
    finally:
        tmp_zip.unlink(missing_ok=True)


def run_cmd(args: list[str], *, env: dict[str, str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run([str(x) for x in args], cwd=ROOT, env=env, check=check)


def create_venv(path: Path) -> Path:
    py = path / "bin/python"
    if not py.is_file():
        venv.EnvBuilder(with_pip=True).create(path)
    return py


def install_core_envs(env: dict[str, str]) -> tuple[Path, Path]:
    print("1/5 配置项目核心 Python 环境 (.venv)…", flush=True)
    core_py = create_venv(ROOT / ".venv")
    run_cmd([core_py, "-m", "pip", "install", "--upgrade", "pip"], env=env, check=False)
    run_cmd(
        [core_py, "-m", "pip", "install", "-r", str(ROOT / "deploy/requirements.lock.txt"), "tzdata>=2025.2"],
        env=env,
    )

    print("2/5 配置酷狗建库工具独立环境…", flush=True)
    skill_dir = ROOT / "skills/kugou-artist-library"
    kugou_py = create_venv(skill_dir / ".venv")
    offline = subprocess.run(
        [
            str(kugou_py), "-m", "pip", "install", "--no-index",
            "--find-links", str(skill_dir / "wheels"),
            "-r", str(skill_dir / "requirements.txt"),
        ],
        cwd=ROOT, env=env,
    )
    if offline.returncode != 0:
        run_cmd([kugou_py, "-m", "pip", "install", "-r", str(skill_dir / "requirements.txt")], env=env)
    return core_py, kugou_py


def install_semantic_env(env: dict[str, str], *, skip: bool) -> dict[str, str]:
    sem_dir = ROOT / "local_data/lyric-tools/semantic"
    if skip:
        print("3/5 按参数跳过 BGE 语义检索环境安装（--skip-semantic）。", flush=True)
        return {"status": "skipped"}
    print("3/5 配置离线 BGE 中文语义检索环境 (local_data/lyric-tools/semantic/.venv)…", flush=True)
    print("    注：模型权重 (model/) 与 180,988 段向量索引 (passages.sqlite) 已随包预置，无需重新下载或重建。", flush=True)
    sem_py = create_venv(sem_dir / ".venv")
    run_cmd([sem_py, "-m", "pip", "install", "--upgrade", "pip"], env=env, check=False)
    lock_file = sem_dir / "requirements.lock.txt"
    locked = subprocess.run(
        [str(sem_py), "-m", "pip", "install", "-r", str(lock_file)],
        cwd=ROOT, env=env,
    )
    mode = "exact_lock"
    if locked.returncode != 0:
        print("    锁版本与当前 Python 小版本存在兼容差异，改用灵活版本安装核心推理包…", flush=True)
        run_cmd(
            [
                str(sem_py), "-m", "pip", "install",
                "FlagEmbedding==1.3.5", "transformers==4.54.1",
                "sentence-transformers", "torch", "numpy", "tzdata", "scikit-learn",
            ],
            env=env,
        )
        mode = "flexible_compat"
    return {"status": "installed", "mode": mode, "python": str(sem_py)}


def register_codex_skills(*, skip: bool) -> list[str]:
    if skip:
        print("4/5 按参数跳过 Codex 全局技能注册（--skip-skills）。", flush=True)
        return []
    codex_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()
    skills_dir = codex_home / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    registered = []
    skill_sources = [
        ROOT / "skills/xiachen-local-core",
        ROOT / "skills/kugou-artist-library",
        ROOT / "skills/xiachen-lyric-alternate",
        ROOT / "skills/music-chart-to-original-song",
    ]
    print(f"4/5 注册 Codex 本地技能至 {skills_dir}…", flush=True)
    for src in skill_sources:
        if not (src / "SKILL.md").is_file():
            continue
        dest = skills_dir / src.name
        if dest.exists() or dest.is_symlink():
            backup = codex_home / "skill-backups/xiachen" / stamp / src.name
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(dest, backup, symlinks=True)
            if dest.is_symlink() or dest.is_file():
                dest.unlink()
            else:
                shutil.rmtree(dest)
        shutil.copytree(
            src,
            dest,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".venv", ".DS_Store"),
            symlinks=False,
        )
        skill_md = dest / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        text += (
            "\n\n## 本机 Codex 工作区绑定\n\n"
            f"- 项目绝对根目录：`{ROOT}`\n"
            f"- 终端命令请在该目录下统一使用：`{ROOT / '.venv/bin/python'} {ROOT / 'local.py'} ...`\n"
            "- 首次接手先读项目根目录 `AGENTS.md`、`data/library/library_state.json`、`context/创作依据与深度调教全纪要_20261127.md`。\n"
        )
        skill_md.write_text(text, encoding="utf-8")
        registered.append(src.name)
    return registered


def render_codex_automation_files() -> Path:
    auto_dir = ROOT / "codex_automation"
    tpl = auto_dir / "prompt_template.txt"
    toml_tpl = auto_dir / "automation.toml.template"
    out_prompt = auto_dir / "可复制粘贴_每日9点定时任务提示词.txt"
    out_toml = auto_dir / "automation.toml.generated"
    if tpl.is_file():
        prompt_text = tpl.read_text(encoding="utf-8").replace("__PROJECT_ROOT__", str(ROOT))
        out_prompt.write_text(prompt_text, encoding="utf-8")
        if toml_tpl.is_file():
            escaped = prompt_text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
            toml_text = (
                toml_tpl.read_text(encoding="utf-8")
                .replace("__PROJECT_ROOT__", str(ROOT))
                .replace("__PROMPT_ESCAPED__", escaped)
            )
            out_toml.write_text(toml_text, encoding="utf-8")
    return out_prompt


def find_node() -> str | None:
    node = shutil.which("node")
    if node:
        return node
    for candidate in (
        "/Applications/Codex.app/Contents/Resources/node",
        "/Applications/ChatGPT.app/Contents/Resources/node",
        "/opt/homebrew/bin/node",
        "/usr/local/bin/node",
    ):
        if Path(candidate).is_file():
            return candidate
    return None


def verify_installation(core_py: Path, env: dict[str, str], check_semantic: bool) -> dict[str, object]:
    print("5/5 校验主库完整性、押韵引擎与语义索引…", flush=True)
    results: dict[str, object] = {}

    chk = subprocess.run([str(core_py), str(ROOT / "local.py"), "check"], cwd=ROOT, env=env, text=True, capture_output=True)
    if chk.returncode != 0:
        raise RuntimeError(f"主库完整性校验失败：\n{chk.stdout}\n{chk.stderr}")
    results["library_check"] = chk.stdout.strip()
    print("   " + chk.stdout.strip(), flush=True)

    kchk = subprocess.run([str(core_py), str(ROOT / "local.py"), "kugou-artist", "check"], cwd=ROOT, env=env, text=True, capture_output=True)
    if kchk.returncode != 0:
        raise RuntimeError(f"歌手建库校验失败：\n{kchk.stdout}\n{kchk.stderr}")
    results["kugou_check"] = kchk.stdout.strip()

    node = find_node()
    if node:
        rhyme = subprocess.run(
            [str(core_py), str(ROOT / "local.py"), "rhyme", "analyze", "晚安\n遗憾"],
            cwd=ROOT, env=env, text=True, capture_output=True,
        )
        results["rhyme_engine"] = "ok" if rhyme.returncode == 0 else f"failed: {rhyme.stderr.strip()}"
        results["node_path"] = node
    else:
        results["rhyme_engine"] = "node_missing (请安装 Node 22+ 以启用 local.py rhyme)"
    print(f"   十三辙押韵引擎：{results['rhyme_engine']}", flush=True)

    if check_semantic:
        sem = subprocess.run(
            [str(core_py), str(ROOT / "local.py"), "semantic", "search", "成年人累了", "--limit", "2"],
            cwd=ROOT, env=env, text=True, capture_output=True,
        )
        results["semantic_search"] = "ok" if sem.returncode == 0 else f"failed: {sem.stderr.strip()}"
        print(f"   BGE 语义取材引擎：{results['semantic_search']}", flush=True)

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="马健涛（中下沉）项目 Mac + Codex 一键安装器")
    parser.add_argument("--skip-semantic", action="store_true", help="跳过安装 BGE 语义推理依赖（仍保留索引文件）")
    parser.add_argument("--skip-skills", action="store_true", help="跳过向 ~/.codex/skills 注册技能")
    args = parser.parse_args()

    if sys.platform != "darwin":
        raise RuntimeError("本一键安装脚本仅用于 macOS。")
    if sys.version_info < (3, 10):
        raise RuntimeError("需要 Python 3.10 或更高版本（推荐 Python 3.12）。")

    print(f"开始安装马健涛（中下沉）Codex 工作流 | 架构: {platform.machine()} | Python: {platform.python_version()}", flush=True)
    unpack_bundle_parts_if_needed()
    env = export_mac_certs(ROOT / "local_data/runtime")
    core_py, _ = install_core_envs(env)
    sem_info = install_semantic_env(env, skip=args.skip_semantic)
    registered = register_codex_skills(skip=args.skip_skills)
    prompt_file = render_codex_automation_files()
    verify = verify_installation(core_py, env, check_semantic=not args.skip_semantic)

    receipt = {
        "installed_at": datetime.now().isoformat(),
        "project_root": str(ROOT),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "registered_codex_skills": registered,
        "semantic": sem_info,
        "verification": verify,
        "daily_automation_prompt": str(prompt_file),
    }
    (ROOT / "codex_install_receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("\n================ 安装完成 ================")
    print(f"1. 项目目录：{ROOT}")
    print(f"2. 已注册 Codex Skills：{', '.join(registered) if registered else '已跳过'}")
    print(f"3. 每日 09:00 定时任务提示词已生成：{prompt_file}")
    print("4. 下一步：打开 Codex App，选择打开上面的项目文件夹，将《Codex首轮接手提示词.txt》粘贴发送即可开始写词。")
    print("   如需启用每日 09:00 自动抓双榜入库，请按《codex_automation/每日9点酷狗双榜自动入库说明.md》在 Automations 中新建定时任务。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"安装停止：{exc}", file=sys.stderr)
        raise SystemExit(1)
