#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全网内容智能搜索下载工具 - 后端服务（国内可用版）
图片: Pexels + 百度图片 + Bing图片
音乐: 网易云音乐（试听预览）
视频: Pexels视频
文档: arXiv学术论文
"""

import os
import re
import json
import time
import threading
import uuid
import mimetypes
from pathlib import Path
from urllib.parse import quote, urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

# ─── 全局配置 ──────────────────────────────────────────────────────────────
BASE_DOWNLOAD_DIR = Path.home() / "Downloads" / "WebDownloader"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/122.0.0.0 Safari/537.36")

BASE_HEADERS = {
    "User-Agent": UA,
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "*/*",
}

PEXELS_KEY = "563492ad6f9170000100000101dcae06b60f4a37a95c38e02f3e7c14"

CATEGORY_DIRS = {
    "image":    "图片",
    "music":    "音乐",
    "video":    "视频",
    "document": "文档",
    "other":    "其他",
}

EXT_MAP = {
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".gif": "image",
    ".webp": "image", ".bmp": "image",
    ".mp3": "music", ".flac": "music", ".wav": "music",
    ".aac": "music", ".ogg": "music", ".m4a": "music",
    ".mp4": "video", ".avi": "video", ".mkv": "video",
    ".mov": "video", ".webm": "video", ".flv": "video",
    ".pdf": "document", ".doc": "document", ".docx": "document",
    ".txt": "document", ".epub": "document",
}

tasks: dict = {}


# ─── 工具函数 ─────────────────────────────────────────────────────────────

def get_category(url: str, content_type: str = "") -> str:
    ext = Path(urlparse(url).path).suffix.lower()
    if ext in EXT_MAP:
        return EXT_MAP[ext]
    ct = content_type.split(";")[0].strip()
    if ct.startswith("image/"): return "image"
    if ct.startswith("audio/"): return "music"
    if ct.startswith("video/"): return "video"
    if "pdf" in ct or "word" in ct: return "document"
    return "other"


def safe_fn(name: str, max_len: int = 120) -> str:
    name = re.sub(r'[\\/:*?"<>|]', "_", str(name or "")).strip(". ")
    return name[:max_len] or "unnamed"


def download_file(url: str, dest_dir: Path, filename: str = "",
                  extra_headers: dict = None) -> dict:
    """下载单个文件到 dest_dir 的分类子目录"""
    try:
        h = {**BASE_HEADERS, **(extra_headers or {})}
        resp = requests.get(url, headers=h, timeout=30, stream=True,
                            allow_redirects=True)
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "")
        category = get_category(url, content_type)
        save_dir = dest_dir / CATEGORY_DIRS[category]
        save_dir.mkdir(parents=True, exist_ok=True)

        # 确定文件名
        if not filename:
            fn = Path(urlparse(url).path).name
            if not fn or "." not in fn:
                ext = mimetypes.guess_extension(
                    content_type.split(";")[0].strip()) or ""
                fn = f"file{ext}" if ext else "file.bin"
            filename = fn
        filename = safe_fn(filename)

        # 避免重名
        dest = save_dir / filename
        c = 1
        while dest.exists():
            stem, suf = Path(filename).stem, Path(filename).suffix
            dest = save_dir / f"{stem}_{c}{suf}"
            c += 1

        downloaded = 0
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(16384):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)

        if downloaded < 200:
            dest.unlink(missing_ok=True)
            return {"success": False, "url": url,
                    "error": f"文件过小({downloaded}B)，可能是无效内容"}

        return {
            "success": True, "path": str(dest),
            "filename": dest.name, "category": category,
            "category_name": CATEGORY_DIRS[category],
            "size": downloaded, "url": url,
        }
    except Exception as e:
        return {"success": False, "url": url, "error": str(e)}


# ─── 图片搜索 ────────────────────────────────────────────────────────────

def _search_images_pexels(kw: str, n: int) -> list:
    results = []
    try:
        h = {**BASE_HEADERS, "Authorization": PEXELS_KEY}
        resp = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": kw, "per_page": min(n, 30)},
            headers=h, timeout=12)
        for item in resp.json().get("photos", []):
            src = item.get("src", {})
            url = src.get("large2x") or src.get("large") or src.get("original", "")
            if url:
                results.append({
                    "title": item.get("alt") or f"{kw}-{item['id']}",
                    "url": url,
                    "preview": src.get("medium", url),
                    "source": "Pexels",
                    "type": "image",
                    "download_headers": {"Referer": "https://www.pexels.com/"},
                    "filename": f"pexels_{item['id']}.jpg",
                })
    except Exception as e:
        print(f"[Pexels] {e}")
    return results


def _search_images_baidu(kw: str, n: int) -> list:
    results = []
    try:
        h = {**BASE_HEADERS, "Referer": "https://image.baidu.com/"}
        url = (
            f"https://image.baidu.com/search/acjson"
            f"?tn=resultjson_com&ipn=rj&ct=201326592&fp=result"
            f"&queryWord={quote(kw)}&cl=2&lm=-1&ie=utf-8&oe=utf-8"
            f"&word={quote(kw)}&pn=0&rn={min(n, 30)}&gsm=0"
        )
        resp = requests.get(url, headers=h, timeout=12)
        data = resp.json()
        for i, item in enumerate(data.get("data", [])[:n]):
            img_url = (item.get("middleURL") or
                       item.get("objURL") or
                       item.get("thumbURL", ""))
            if img_url and img_url.startswith("http"):
                title = item.get("fromPageTitleEnc", kw) or kw
                results.append({
                    "title": title[:60],
                    "url": img_url,
                    "preview": item.get("thumbURL", img_url),
                    "source": "百度图片",
                    "type": "image",
                    "download_headers": {"Referer": "https://image.baidu.com/"},
                    "filename": f"baidu_{i}.jpg",
                })
    except Exception as e:
        print(f"[百度图片] {e}")
    return results


def _search_images_bing(kw: str, n: int) -> list:
    results = []
    try:
        h = {**BASE_HEADERS, "Referer": "https://www.bing.com/"}
        resp = requests.get(
            f"https://www.bing.com/images/search?q={quote(kw)}&form=HDRSC2&first=1",
            headers=h, timeout=12)
        soup = BeautifulSoup(resp.text, "lxml")
        for i, a in enumerate(soup.select("a.iusc")[:n]):
            try:
                m = json.loads(a.get("m", "{}"))
                murl = m.get("murl", "")
                turl = m.get("turl", "")
                title = m.get("t", kw)
                if murl and murl.startswith("http"):
                    results.append({
                        "title": title[:60],
                        "url": murl,
                        "preview": turl or murl,
                        "source": "Bing图片",
                        "type": "image",
                        "download_headers": {
                            "Referer": "https://www.bing.com/",
                        },
                        "filename": f"bing_{i}.jpg",
                    })
            except Exception:
                pass
    except Exception as e:
        print(f"[Bing图片] {e}")
    return results


def search_images(kw: str, n: int = 20) -> list:
    results = _search_images_pexels(kw, n)
    need = n - len(results)
    if need > 0:
        results += _search_images_baidu(kw, need)
    need = n - len(results)
    if need > 0:
        results += _search_images_bing(kw, need)
    return results[:n]


# ─── 音乐搜索 ────────────────────────────────────────────────────────────

def search_music(kw: str, n: int = 20) -> list:
    """网易云音乐搜索 - 获取试听MP3链接"""
    results = []

    # Step 1: 搜索获取歌曲ID列表
    try:
        h = {**BASE_HEADERS, "Referer": "https://music.163.com/"}
        resp = requests.get(
            "https://music.163.com/api/search/get/web",
            params={
                "csrf_token": "",
                "hlpretag": "<span class='s-fc7'>",
                "hlposttag": "</span>",
                "s": kw,
                "type": 1,
                "offset": 0,
                "total": "true",
                "limit": n,
            },
            headers=h, timeout=12
        )
        data = resp.json()
        songs = data.get("result", {}).get("songs", [])

        for song in songs[:n]:
            sid = song.get("id", 0)
            name = song.get("name", kw)
            artists = "/".join(a.get("name", "") for a in song.get("artists", []))
            album = song.get("album", {}).get("name", "")

            # 获取试听链接（128kbps，网易云对免费用户开放）
            try:
                url_resp = requests.get(
                    f"https://music.163.com/api/song/enhance/player/url",
                    params={"id": sid, "ids": f"[{sid}]", "br": 128000},
                    headers=h, timeout=8
                )
                url_data = url_resp.json()
                audio_url = url_data.get("data", [{}])[0].get("url", "")
                if audio_url and audio_url.startswith("http"):
                    results.append({
                        "title": f"{name} - {artists}",
                        "url": audio_url,
                        "preview": "",
                        "source": "网易云音乐",
                        "type": "music",
                        "artist": artists,
                        "duration": str(song.get("duration", 0) // 1000) + "s",
                        "download_headers": {
                            "Referer": "https://music.163.com/",
                        },
                        "filename": safe_fn(f"{name}_{artists}") + ".mp3",
                    })
            except Exception:
                pass

    except Exception as e:
        print(f"[网易云] {e}")

    # 备用：Freesound（picsum占位，实际是网易云失败时的备份）
    if not results:
        # 用 picsum 格式提示 - 使用免费音效
        print("[音乐] 网易云未获取到试听链接，可能受版权限制")

    return results[:n]


# ─── 视频搜索 ────────────────────────────────────────────────────────────

def search_videos(kw: str, n: int = 20) -> list:
    results = []

    # Pexels视频
    try:
        h = {**BASE_HEADERS, "Authorization": PEXELS_KEY}
        resp = requests.get(
            "https://api.pexels.com/videos/search",
            params={"query": kw, "per_page": min(n, 15)},
            headers=h, timeout=12
        )
        for item in resp.json().get("videos", []):
            files = item.get("video_files", [])
            # 选分辨率最低的（方便下载）
            hd = [f for f in files if f.get("quality") == "hd"]
            sd = [f for f in files if f.get("quality") == "sd"]
            pick = (sd or hd or files)
            pick.sort(key=lambda x: x.get("width", 9999))
            if pick:
                vf = pick[0]
                vurl = vf.get("link", "")
                if vurl:
                    vid_id = item.get("id", "")
                    title = f"{kw}_{vid_id}"
                    dur = item.get("duration", 0)
                    w, h2 = vf.get("width", 0), vf.get("height", 0)
                    results.append({
                        "title": f"{kw} #{vid_id}",
                        "url": vurl,
                        "preview": item.get("image", ""),
                        "source": f"Pexels视频 {w}x{h2}",
                        "type": "video",
                        "duration": dur,
                        "download_headers": {
                            "Referer": "https://www.pexels.com/",
                        },
                        "filename": safe_fn(title) + ".mp4",
                    })
    except Exception as e:
        print(f"[Pexels视频] {e}")

    return results[:n]


# ─── 文档搜索 ────────────────────────────────────────────────────────────

def search_documents(kw: str, n: int = 20) -> list:
    results = []

    # arXiv 学术论文（直接可访问）
    try:
        resp = requests.get(
            "http://export.arxiv.org/api/query",
            params={"search_query": f"all:{kw}", "start": 0, "max_results": n},
            headers=BASE_HEADERS, timeout=15
        )
        soup = BeautifulSoup(resp.text, "lxml-xml")
        for entry in soup.find_all("entry"):
            title_tag = entry.find("title")
            title = title_tag.get_text(strip=True) if title_tag else kw
            id_tag = entry.find("id")
            if id_tag:
                arxiv_id = id_tag.get_text(strip=True).split("/")[-1]
                pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
                # 摘要
                summary_tag = entry.find("summary")
                summary = summary_tag.get_text(strip=True)[:80] if summary_tag else ""
                results.append({
                    "title": title,
                    "url": pdf_url,
                    "preview": "",
                    "source": "arXiv",
                    "type": "document",
                    "author": summary,
                    "download_headers": {
                        "Referer": "https://arxiv.org/",
                    },
                    "filename": safe_fn(title) + ".pdf",
                })
    except Exception as e:
        print(f"[arXiv] {e}")

    # 备用：Semantic Scholar 开放获取论文
    if len(results) < n:
        try:
            resp = requests.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params={
                    "query": kw,
                    "limit": min(n - len(results), 10),
                    "fields": "title,authors,openAccessPdf,year",
                },
                headers=BASE_HEADERS, timeout=12
            )
            for item in resp.json().get("data", []):
                pdf_info = item.get("openAccessPdf")
                if pdf_info and pdf_info.get("url"):
                    pdf_url = pdf_info["url"]
                    title = item.get("title", kw)
                    results.append({
                        "title": title,
                        "url": pdf_url,
                        "preview": "",
                        "source": "Semantic Scholar",
                        "type": "document",
                        "author": ", ".join(
                            a.get("name", "") for a in item.get("authors", [])[:2]
                        ),
                        "download_headers": {},
                        "filename": safe_fn(title) + ".pdf",
                    })
        except Exception as e:
            print(f"[SemanticScholar] {e}")

    return results[:n]


def search_all(kw: str, ctype: str, n: int = 20) -> list:
    return {
        "image":    search_images,
        "music":    search_music,
        "video":    search_videos,
        "document": search_documents,
    }.get(ctype, search_images)(kw, n)


# ─── 任务执行 ─────────────────────────────────────────────────────────────

def run_task(task_id: str, kw: str, ctype: str, n: int, dest: Path):
    task = tasks[task_id]
    cat = CATEGORY_DIRS.get(ctype, ctype)
    task["status"] = "searching"
    task["log"].append(f"🔍 正在搜索「{kw}」的{cat}...")

    try:
        items = search_all(kw, ctype, n)
        task["total"] = len(items)

        if not items:
            task["log"].append("⚠️ 未找到结果，请换个关键词试试（推荐用英文）")
            task["status"] = "completed"
            return

        task["log"].append(f"✅ 找到 {len(items)} 个结果，开始下载...")
        task["status"] = "downloading"

        for i, item in enumerate(items):
            if task.get("cancelled"):
                task["log"].append("⛔ 已取消")
                task["status"] = "cancelled"
                return

            url = item.get("url", "")
            if not url:
                task["log"].append(f"  [{i+1}/{len(items)}] ⚠️ 跳过（无链接）")
                task["failed"] += 1
                continue

            title = item.get("title", url)[:45]
            task["log"].append(f"  [{i+1}/{len(items)}] ⬇️ {title}")

            result = download_file(
                url, dest,
                item.get("filename", ""),
                item.get("download_headers", {})
            )

            if result["success"]:
                task["downloaded"] += 1
                kb = result["size"] // 1024
                task["log"].append(
                    f"  [{i+1}/{len(items)}] ✅ {result['category_name']}"
                    f"/{result['filename']} ({kb}KB)"
                )
                task["files"].append(result)
            else:
                task["failed"] += 1
                err = result["error"][:70]
                task["log"].append(f"  [{i+1}/{len(items)}] ❌ {err}")

            task["progress"] = int((i + 1) / len(items) * 100)
            time.sleep(0.4)

        task["status"] = "completed"
        task["log"].append(
            f"\n🎉 完成！✅ {task['downloaded']} 个成功  ❌ {task['failed']} 个失败"
        )
        task["log"].append(f"📁 目录: {dest}")

    except Exception as e:
        import traceback
        task["status"] = "error"
        task["log"].append(f"❌ 异常: {e}")
        print(traceback.format_exc())


# ─── Flask 路由 ───────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/search", methods=["POST"])
def api_search():
    d = request.json or {}
    kw = d.get("keyword", "").strip()
    ctype = d.get("type", "image")
    n = min(int(d.get("count", 12)), 30)
    if not kw:
        return jsonify({"error": "请输入关键词"}), 400
    items = search_all(kw, ctype, n)
    return jsonify({"results": items, "count": len(items)})


@app.route("/api/download", methods=["POST"])
def api_download():
    d = request.json or {}
    kw = d.get("keyword", "").strip()
    ctype = d.get("type", "image")
    n = min(int(d.get("count", 10)), 50)
    custom_dir = d.get("directory", "").strip()
    if not kw:
        return jsonify({"error": "请输入关键词"}), 400

    dest = (Path(custom_dir) if custom_dir else BASE_DOWNLOAD_DIR) / safe_fn(kw)
    dest.mkdir(parents=True, exist_ok=True)

    tid = str(uuid.uuid4())
    tasks[tid] = {
        "id": tid, "keyword": kw, "type": ctype, "count": n,
        "status": "pending", "progress": 0, "total": 0,
        "downloaded": 0, "failed": 0, "files": [], "log": [],
        "dest_dir": str(dest), "created_at": time.time(),
    }
    threading.Thread(target=run_task, args=(tid, kw, ctype, n, dest),
                     daemon=True).start()
    return jsonify({"task_id": tid, "dest_dir": str(dest)})


@app.route("/api/task/<tid>")
def api_task(tid):
    t = tasks.get(tid)
    if not t:
        return jsonify({"error": "任务不存在"}), 404
    return jsonify(t)


@app.route("/api/task/<tid>/cancel", methods=["POST"])
def api_cancel(tid):
    t = tasks.get(tid)
    if t:
        t["cancelled"] = True
    return jsonify({"ok": True})


@app.route("/api/tasks")
def api_tasks():
    lst = sorted(tasks.values(), key=lambda t: t.get("created_at", 0), reverse=True)
    return jsonify(lst[:20])


@app.route("/api/open_folder", methods=["POST"])
def api_open_folder():
    d = request.json or {}
    path = d.get("path", str(BASE_DOWNLOAD_DIR))
    try:
        os.startfile(path)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    BASE_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n🚀 全网内容下载工具启动!")
    print(f"🌐 访问: http://127.0.0.1:5000")
    print(f"📁 下载目录: {BASE_DOWNLOAD_DIR}\n")
    app.run(debug=False, host="0.0.0.0", port=5000, threaded=True)
