"""
Ứng dụng Desktop đơn giản cho người dùng phổ thông (Không cần biết code).
Chỉ cần mở app -> dán Gemini API Key -> nhập chủ đề (Prompt) -> bấm TẠO VIDEO NGAY.
Hỗ trợ giao diện cửa sổ (Tkinter) trên Windows/macOS/Linux và chế độ cấu hình nhanh trên Terminal nếu thiếu Tk.
"""

import json
import os
import platform
import queue
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
ENV_EXAMPLE_PATH = BASE_DIR / ".env.example"
CONFIG_PATH = BASE_DIR / "app_config.json"
WORKSPACE_DIR = BASE_DIR / "workspace"

VOICE_OPTIONS = [
    ("vanthanhthu", "vanthanhthu — Nam trầm khoa học (Nhanh, khuyên dùng)"),
    ("review_phim", "review_phim — Nữ Review Phim (Dồn dập, kịch tính)"),
    ("gen_z", "gen_z — Nữ Gen Z (Tươi sáng, bắt trend)"),
    ("giat_gan", "giat_gan — Nam Giật Gân (Bí ẩn, tài liệu)"),
    ("nam_review", "nam_review — Nam Hiện Đại (Công nghệ, tài chính)"),
    ("clone", "clone — Giọng Clone Offline (từ workspace/voice-preview.mp3)"),
]

ASPECT_OPTIONS = [
    ("9:16", "9:16 — Dọc (TikTok / YouTube Shorts / Reels)"),
    ("16:9", "16:9 — Ngang (YouTube / Laptop)"),
    ("both", "both — Cả 2 (Điện thoại 9:16 + Laptop 16:9)"),
]

SUB_OPTIONS = [
    ("none", "none — Không phụ đề (Khung hình sạch 100%)"),
    ("tiktok_white", "tiktok_white — Phụ đề chữ trắng viền đen (Chuẩn tài liệu)"),
    ("tiktok_yellow", "tiktok_yellow — Phụ đề TikTok chữ vàng viền đen"),
]


def load_env_dict() -> Dict[str, str]:
    """Đọc các biến từ file .env (hoặc .env.example nếu chưa có .env)."""
    target = ENV_PATH if ENV_PATH.exists() else ENV_EXAMPLE_PATH
    data: Dict[str, str] = {}
    if not target.exists():
        return data
    for line in target.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        data[k] = v
    return data


def save_env_keys(updates: Dict[str, str]) -> None:
    """Cập nhật khóa API vào file .env mà vẫn giữ nguyên các cấu hình khác."""
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()
    elif ENV_EXAMPLE_PATH.exists():
        lines = ENV_EXAMPLE_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()
    else:
        lines = []

    remaining = dict(updates)
    new_lines: List[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                val = remaining.pop(key)
                new_lines.append(f'{key}="{val}"')
                continue
        new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f'{key}="{val}"')

    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def load_app_config() -> Dict[str, object]:
    """Đọc cấu hình lần chạy gần nhất từ app_config.json."""
    defaults: Dict[str, object] = {
        "topic": "Bí mật lăng mộ Tần Thủy Hoàng",
        "duration_mins": 3.0,
        "voice": "vanthanhthu",
        "aspect": "9:16",
        "sub_style": "none",
        "sub_font": "",
        "sub_font_size": 0,
        "max_mb": 20.0,
        "footage": "",
        "script_file": "",
    }
    if CONFIG_PATH.exists():
        try:
            loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                defaults.update(loaded)
        except Exception:
            pass
    return defaults


def save_app_config(cfg: Dict[str, object]) -> None:
    """Lưu cấu hình đơn giản vào app_config.json."""
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_cli_command(cfg: Dict[str, object]) -> List[str]:
    """Tạo lệnh chạy main.py từ cấu hình người dùng."""
    topic = str(cfg.get("topic") or "").strip() or "Bí mật lăng mộ Tần Thủy Hoàng"
    duration = str(cfg.get("duration_mins") or "3.0").strip()
    voice = str(cfg.get("voice") or "vanthanhthu").strip()
    aspect = str(cfg.get("aspect") or "9:16").strip()
    sub_style = str(cfg.get("sub_style") or "none").strip()
    sub_font = str(cfg.get("sub_font") or "").strip()
    try:
        sub_font_size = int(cfg.get("sub_font_size") or 0)
    except (TypeError, ValueError):
        sub_font_size = 0
    max_mb = str(cfg.get("max_mb", "20.0")).strip()
    footage = str(cfg.get("footage") or "").strip()
    script_file = str(cfg.get("script_file") or "").strip()

    cmd = [
        sys.executable,
        str(BASE_DIR / "main.py"),
        "--broll",
        topic,
        "--duration",
        duration,
        "--voice",
        voice,
        "--aspect",
        aspect,
        "--sub-style",
        sub_style,
        "--max-mb",
        max_mb,
    ]
    if sub_font:
        cmd.extend(["--sub-font", sub_font])
    if sub_font_size > 0:
        cmd.extend(["--sub-font-size", str(sub_font_size)])
    if footage:
        cmd.extend(["--footage", footage])
    if script_file:
        cmd.extend(["--script-file", script_file])
    return cmd


def build_flow_prep_command(cfg: Dict[str, object]) -> List[str]:
    """Tạo lệnh Bước 1 Google Flow: sinh kịch bản + audio sạch + file flow_prompts.txt."""
    cmd = build_cli_command(cfg)
    cmd.append("--flow")
    return cmd


def build_flow_render_command(flow_run_dir: str, cfg: Dict[str, object]) -> List[str]:
    """Tạo lệnh Bước 2 Google Flow: ghép các clip đã upload vào flow_clips/ thành video hoàn chỉnh."""
    aspect = str(cfg.get("aspect") or "9:16").strip()
    sub_style = str(cfg.get("sub_style") or "tiktok_white").strip()
    max_mb = str(cfg.get("max_mb", "20.0")).strip()
    sub_font = str(cfg.get("sub_font") or "").strip()
    try:
        sub_font_size = int(cfg.get("sub_font_size") or 0)
    except (TypeError, ValueError):
        sub_font_size = 0

    cmd = [
        sys.executable,
        str(BASE_DIR / "main.py"),
        "--broll-flow-render",
        str(flow_run_dir).strip(),
        "--aspect",
        aspect,
        "--sub-style",
        sub_style,
        "--max-mb",
        max_mb,
    ]
    if sub_font:
        cmd.extend(["--sub-font", sub_font])
    if sub_font_size > 0:
        cmd.extend(["--sub-font-size", str(sub_font_size)])
    return cmd


def estimate_progress_from_log(line: str) -> Optional[tuple]:
    """Ước lượng % tiến trình từ dòng log thực tế của backend."""
    if "MASTER VIDEO ĐÃ HOÀN TẤT" in line or "HOÀN TẤT THÀNH CÔNG" in line:
        return (100.0, 100.0, "Hoàn tất 100%!")
    if "[B-Roll Render]" in line:
        return (88.0, 97.0, "Đang xuất video hoàn chỉnh (1080p)...")
    if "Đang kết nối các phân đoạn" in line:
        return (80.0, 87.0, "Đang ghép nối các phân đoạn B-Roll...")
    if "[B-Roll Video Assembler]" in line:
        return (68.0, 79.0, "Đang cắt dựng B-Roll nhịp 3-5s...")
    if "[B-Roll Auto-Fetch]" in line or "[B-Roll Footage]" in line or "[B-Roll Studio]" in line:
        return (48.0, 67.0, "Đang tìm & kiểm duyệt video tư liệu đúng chủ đề...")
    if "[TTS Studio Master]" in line or "Thu âm hoàn tất" in line:
        return (44.0, 47.0, "Đã hoàn tất thu âm & hòa âm studio")
    if "[B-Roll Audio]" in line or "[Voice Clone Vi]" in line:
        return (28.0, 43.0, "Đang lồng tiếng & hòa âm nhạc nền...")
    if "Kịch bản đã sẵn sàng" in line:
        return (24.0, 27.0, "Đã soạn xong kịch bản")
    if "[B-Roll Director]" in line:
        return (10.0, 23.0, "Đang soạn kịch bản bằng AI...")
    return None


def open_folder(path: Path) -> None:
    """Mở file hoặc thư mục kết quả bằng trình quản lý tệp / trình phát mặc định."""
    if not path.suffix and not path.exists():
        path.mkdir(parents=True, exist_ok=True)
    sys_name = platform.system()
    if sys_name == "Windows":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys_name == "Darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def run_gui_app() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, ttk

    root = tk.Tk()
    root.title("wav2video — Google Flow Video Studio")
    root.geometry("880x780")
    root.minsize(760, 680)

    env_data = load_env_dict()
    cfg_data = load_app_config()

    gemini_key = env_data.get("GEMINI_API_KEY", "")
    if gemini_key == "YOUR_GEMINI_API_KEY_HERE":
        gemini_key = ""

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    main_frame = ttk.Frame(root, padding=12)
    main_frame.pack(fill=tk.BOTH, expand=True)

    # Header
    ttk.Label(
        main_frame,
        text="🎬 wav2video — Google Flow Video Studio",
        font=("Segoe UI", 14, "bold"),
    ).pack(anchor="w")
    ttk.Label(
        main_frame,
        text="Bước 1: Tạo Kịch bản, Audio sạch & Prompt Flow  →  Bước 2: Upload video từ Google Flow & Ghép thành phim hoàn chỉnh.",
        foreground="#555555",
    ).pack(anchor="w", pady=(2, 8))

    notebook = ttk.Notebook(main_frame)
    notebook.pack(fill=tk.BOTH, expand=True)

    tab1 = ttk.Frame(notebook, padding=10)
    tab2 = ttk.Frame(notebook, padding=10)
    notebook.add(tab1, text=" ✨ Bước 1: Tạo Prompt Flow & Audio ")
    notebook.add(tab2, text=" 🎞️ Bước 2: Xem Prompt, Upload Video & Xuất Phim ")

    # === TAB 1: API KEY, CHỦ ĐỀ, CẤU HÌNH, TẠO PROMPT FLOW ===
    api_frame = ttk.LabelFrame(tab1, text="1. API Key (Tự động lưu vào .env)", padding=8)
    api_frame.pack(fill=tk.X, pady=(0, 8))

    ttk.Label(api_frame, text="Gemini API Key (*):").grid(row=0, column=0, sticky="w", padx=(0, 8))
    gemini_var = tk.StringVar(value=gemini_key)
    gemini_entry = ttk.Entry(api_frame, textvariable=gemini_var, show="*", width=55)
    gemini_entry.grid(row=0, column=1, sticky="ew", padx=(0, 6))

    show_key = tk.BooleanVar(value=False)

    def toggle_key() -> None:
        gemini_entry.config(show="" if show_key.get() else "*")

    ttk.Checkbutton(api_frame, text="Hiện", variable=show_key, command=toggle_key).grid(row=0, column=2)
    api_frame.columnconfigure(1, weight=1)

    # 2. Prompt & Content Frame
    prompt_frame = ttk.LabelFrame(tab1, text="2. Nội dung / Chủ đề Video", padding=8)
    prompt_frame.pack(fill=tk.X, pady=(0, 8))

    ttk.Label(prompt_frame, text="Chủ đề / Prompt:").grid(row=0, column=0, sticky="nw", padx=(0, 8))
    topic_text = tk.Text(prompt_frame, height=3, wrap=tk.WORD, font=("Segoe UI", 10))
    topic_text.insert("1.0", str(cfg_data.get("topic", "")))
    topic_text.grid(row=0, column=1, columnspan=2, sticky="ew")

    ttk.Label(prompt_frame, text="File kịch bản JSON (Tùy chọn):").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
    script_var = tk.StringVar(value=str(cfg_data.get("script_file", "")))
    ttk.Entry(prompt_frame, textvariable=script_var).grid(row=1, column=1, sticky="ew", pady=(6, 0), padx=(0, 6))

    def browse_script() -> None:
        p = filedialog.askopenfilename(
            title="Chọn file kịch bản JSON",
            initialdir=str(BASE_DIR),
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if p:
            script_var.set(p)

    ttk.Button(prompt_frame, text="Chọn file...", command=browse_script).grid(row=1, column=2, pady=(6, 0))
    prompt_frame.columnconfigure(1, weight=1)

    # 3. Video Settings Frame
    opt_frame = ttk.LabelFrame(tab1, text="3. Tùy chỉnh Audio, Khổ Video & Phụ đề", padding=8)
    opt_frame.pack(fill=tk.X, pady=(0, 8))

    ttk.Label(opt_frame, text="Thời lượng (phút):").grid(row=0, column=0, sticky="w", padx=(0, 8))
    dur_var = tk.StringVar(value=str(cfg_data.get("duration_mins", 3.0)))
    ttk.Combobox(opt_frame, textvariable=dur_var, values=["1.0", "2.0", "3.0", "4.0", "5.0", "7.0", "10.0"], width=10).grid(
        row=0, column=1, sticky="w", padx=(0, 16)
    )

    ttk.Label(opt_frame, text="Khổ video:").grid(row=0, column=2, sticky="w", padx=(0, 8))
    aspect_labels = [lbl for _, lbl in ASPECT_OPTIONS]
    cur_aspect = str(cfg_data.get("aspect", "9:16"))
    aspect_default = next((lbl for k, lbl in ASPECT_OPTIONS if k == cur_aspect), aspect_labels[0])
    aspect_var = tk.StringVar(value=aspect_default)
    ttk.Combobox(opt_frame, textvariable=aspect_var, values=aspect_labels, state="readonly", width=34).grid(
        row=0, column=3, sticky="ew"
    )

    ttk.Label(opt_frame, text="Giọng đọc:").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
    voice_labels = [lbl for _, lbl in VOICE_OPTIONS]
    cur_voice = str(cfg_data.get("voice", "vanthanhthu"))
    voice_default = next((lbl for k, lbl in VOICE_OPTIONS if k == cur_voice), voice_labels[0])
    voice_var = tk.StringVar(value=voice_default)
    ttk.Combobox(opt_frame, textvariable=voice_var, values=voice_labels, state="readonly").grid(
        row=1, column=1, columnspan=3, sticky="ew", pady=(6, 0)
    )

    ttk.Label(opt_frame, text="Phụ đề:").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
    sub_labels = [lbl for _, lbl in SUB_OPTIONS]
    cur_sub = str(cfg_data.get("sub_style", "tiktok_white"))
    sub_default = next((lbl for k, lbl in SUB_OPTIONS if k == cur_sub), sub_labels[0])
    sub_var = tk.StringVar(value=sub_default)
    ttk.Combobox(opt_frame, textvariable=sub_var, values=sub_labels, state="readonly").grid(
        row=2, column=1, columnspan=3, sticky="ew", pady=(6, 0)
    )

    ttk.Label(opt_frame, text="Font phụ đề (.ttf):").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
    sub_font_var = tk.StringVar(value=str(cfg_data.get("sub_font", "")))
    ttk.Entry(opt_frame, textvariable=sub_font_var).grid(row=3, column=1, columnspan=2, sticky="ew", pady=(6, 0), padx=(0, 6))

    def browse_sub_font() -> None:
        p = filedialog.askopenfilename(
            title="Chọn file font phụ đề (.ttf / .otf)",
            initialdir=str(BASE_DIR),
            filetypes=[("Font files", "*.ttf *.otf"), ("All files", "*.*")],
        )
        if p:
            sub_font_var.set(p)

    ttk.Button(opt_frame, text="Chọn .ttf...", command=browse_sub_font).grid(row=3, column=3, sticky="w", pady=(6, 0))

    ttk.Label(opt_frame, text="Cỡ chữ phụ đề:").grid(row=4, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
    try:
        cur_size = int(cfg_data.get("sub_font_size") or 0)
    except (TypeError, ValueError):
        cur_size = 0
    sub_size_var = tk.StringVar(value="Tự động" if cur_size <= 0 else str(cur_size))
    ttk.Combobox(
        opt_frame,
        textvariable=sub_size_var,
        values=["Tự động", "32", "48", "64", "72", "92", "110"],
        width=10,
    ).grid(row=4, column=1, sticky="w", pady=(6, 0), padx=(0, 16))
    ttk.Label(opt_frame, text="Block Flow (giây):").grid(row=4, column=2, sticky="w", padx=(0, 8), pady=(6, 0))
    block_sec_var = tk.StringVar(value=str(cfg_data.get("block_sec", "8.0")))
    ttk.Combobox(opt_frame, textvariable=block_sec_var, values=["8.0", "14.0"], width=10).grid(
        row=4, column=3, sticky="w", pady=(6, 0)
    )
    opt_frame.columnconfigure(3, weight=1)

    # Action bar Tab 1
    btn_frame = ttk.Frame(tab1)
    btn_frame.pack(fill=tk.X, pady=(2, 8))

    proc_ref: Dict[str, Optional[subprocess.Popen]] = {"proc": None}
    last_video_ref: Dict[str, Optional[Path]] = {"path": None}
    log_queue: "queue.Queue[str]" = queue.Queue()
    progress_state: Dict[str, object] = {"pct": 0.0, "cap": 0.0, "running": False, "label": "Sẵn sàng (0%)"}

    def collect_config() -> Dict[str, object]:
        v_code = next((k for k, lbl in VOICE_OPTIONS if lbl == voice_var.get()), "vanthanhthu")
        a_code = next((k for k, lbl in ASPECT_OPTIONS if lbl == aspect_var.get()), "9:16")
        s_code = next((k for k, lbl in SUB_OPTIONS if lbl == sub_var.get()), "tiktok_white")
        try:
            dur_val = max(0.5, min(30.0, float(dur_var.get().strip())))
        except ValueError:
            dur_val = 3.0
        size_raw = sub_size_var.get().strip().lower()
        if size_raw in ("tự động", "auto", ""):
            size_val = 0
        else:
            try:
                size_val = max(8, min(200, int(float(size_raw))))
            except ValueError:
                size_val = 0
        return {
            "topic": topic_text.get("1.0", tk.END).strip(),
            "duration_mins": dur_val,
            "voice": v_code,
            "aspect": a_code,
            "sub_style": s_code,
            "sub_font": sub_font_var.get().strip(),
            "sub_font_size": size_val,
            "block_sec": block_sec_var.get().strip() or "8.0",
            "footage": "",
            "script_file": script_var.get().strip(),
        }

    def save_all() -> Dict[str, object]:
        save_env_keys({"GEMINI_API_KEY": gemini_var.get().strip()})
        cfg = collect_config()
        save_app_config(cfg)
        return cfg

    def append_log(msg: str) -> None:
        log_box.configure(state=tk.NORMAL)
        log_box.insert(tk.END, msg)
        log_box.see(tk.END)
        log_box.configure(state=tk.DISABLED)

    def poll_logs() -> None:
        while not log_queue.empty():
            line = log_queue.get_nowait()
            append_log(line)
            est = estimate_progress_from_log(line)
            if est is not None:
                min_p, cap_p, lbl = est
                progress_state["pct"] = max(float(progress_state["pct"]), min_p)
                progress_state["cap"] = max(float(progress_state["cap"]), cap_p)
                progress_state["label"] = lbl

        if progress_state["running"]:
            cur = float(progress_state["pct"])
            cap = float(progress_state["cap"])
            if cur < cap:
                progress_state["pct"] = min(cap, cur + 0.35)
        cur_pct = float(progress_state["pct"])
        progress_bar["value"] = cur_pct
        progress_lbl_var.set(f"{progress_state['label']} — {int(round(cur_pct))}%")
        root.after(200, poll_logs)

    flow_dir_var = tk.StringVar(value="")

    def _refresh_flow_tab() -> None:
        fd = flow_dir_var.get().strip()
        clips_listbox.delete(0, tk.END)
        if not fd or not Path(fd).exists():
            flow_status_var.set("Chưa có dự án Flow. Hãy chạy Bước 1 hoặc chọn thư mục.")
            return
        rd = Path(fd)
        pf = rd / "flow_prompts.txt"
        if pf.exists():
            prompt_preview.configure(state=tk.NORMAL)
            prompt_preview.delete("1.0", tk.END)
            prompt_preview.insert("1.0", pf.read_text(encoding="utf-8"))
            prompt_preview.configure(state=tk.DISABLED)
        cdir = rd / "flow_clips"
        clips = sorted(
            [p for p in cdir.iterdir() if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm")],
            key=lambda p: p.name.lower(),
        ) if cdir.exists() else []
        for cp in clips:
            clips_listbox.insert(tk.END, f"{cp.name} ({cp.stat().st_size / (1024*1024):.1f} MB)")
        flow_status_var.set(f"Dự án: {rd.name} | Đã nạp {len(clips)} video Flow")

    def _launch_subprocess(cmd: List[str], start_msg: str, switch_to_tab2_on_ok: bool = False) -> None:
        if proc_ref["proc"] is not None:
            return
        log_box.configure(state=tk.NORMAL)
        log_box.delete("1.0", tk.END)
        log_box.configure(state=tk.DISABLED)
        append_log(start_msg)

        flow_prep_btn.configure(state=tk.DISABLED)
        flow_render_btn.configure(state=tk.DISABLED)
        stop_btn.configure(state=tk.NORMAL)
        play_btn.configure(state=tk.DISABLED)
        last_video_ref["path"] = None
        progress_state.update({"pct": 4.0, "cap": 9.0, "running": True, "label": "Đang khởi tạo..."})

        def worker() -> None:
            env = os.environ.copy()
            env["PYTHONPATH"] = f"{BASE_DIR}{os.pathsep}{env.get('PYTHONPATH', '')}"
            env["PYTHONIOENCODING"] = "utf-8"
            env["GEMINI_API_KEY"] = gemini_var.get().strip()
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(BASE_DIR),
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                )
                proc_ref["proc"] = proc
                assert proc.stdout is not None
                for line in proc.stdout:
                    log_queue.put(line)
                    m_flow = re.search(r"FLOW_RUN_DIR=(.+)", line)
                    if m_flow:
                        fdir = m_flow.group(1).strip()
                        root.after(0, lambda d=fdir: (flow_dir_var.set(d), _refresh_flow_tab()))
                    m_vid = re.search(r"(?:Video thành phẩm\s*:|MASTER VIDEO ĐÃ HOÀN TẤT\s*:)\s*(.+?\.mp4)", line)
                    if m_vid:
                        cand = Path(m_vid.group(1).strip())
                        if cand.exists():
                            last_video_ref["path"] = cand
                code = proc.wait()
                if code == 0:
                    progress_state.update({"pct": 100.0, "cap": 100.0, "running": False, "label": "Hoàn tất"})
                    log_queue.put("\n✅ HOÀN TẤT!\n")
                    if switch_to_tab2_on_ok:
                        root.after(0, lambda: (_refresh_flow_tab(), notebook.select(tab2)))
                else:
                    progress_state.update({"running": False, "label": f"Đã dừng (mã {code})"})
                    log_queue.put(f"\n⚠️ Tiến trình dừng với mã lỗi: {code}\n")
            except Exception as exc:
                progress_state.update({"running": False, "label": "Lỗi khởi chạy"})
                log_queue.put(f"\n❌ Lỗi khởi chạy: {exc}\n")
            finally:
                proc_ref["proc"] = None
                has_vid = last_video_ref["path"] is not None and last_video_ref["path"].exists()
                root.after(
                    0,
                    lambda: (
                        flow_prep_btn.configure(state=tk.NORMAL),
                        flow_render_btn.configure(state=tk.NORMAL),
                        stop_btn.configure(state=tk.DISABLED),
                        play_btn.configure(state=tk.NORMAL if has_vid else tk.DISABLED),
                        _refresh_flow_tab(),
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def start_flow_prep() -> None:
        if proc_ref["proc"] is not None:
            return
        if not gemini_var.get().strip():
            messagebox.showwarning("Thiếu API Key", "Vui lòng nhập Gemini API Key trước khi tạo Prompt Flow!")
            return
        cfg = save_all()
        if not cfg["topic"] and not cfg["script_file"]:
            messagebox.showwarning("Thiếu nội dung", "Vui lòng nhập Chủ đề / Prompt hoặc chọn file kịch bản JSON!")
            return
        cmd = build_flow_prep_command(cfg)
        bsec = str(cfg.get("block_sec") or "8.0").strip()
        cmd.extend(["--block-sec", bsec])
        _launch_subprocess(
            cmd,
            f"✨ Bước 1 Google Flow: Đang tạo Kịch bản + Audio + Prompt ({bsec}s/block)...\n📌 Chủ đề: {cfg['topic']}\n\n",
            switch_to_tab2_on_ok=True,
        )

    def start_flow_render() -> None:
        if proc_ref["proc"] is not None:
            return
        fdir = flow_dir_var.get().strip()
        if not fdir or not Path(fdir).exists():
            messagebox.showwarning("Chưa có thư mục Flow", "Hãy chạy Bước 1 (Tạo Prompt Flow) hoặc chọn thư mục dự án Flow trước!")
            return
        cfg = save_all()
        notebook.select(tab1)
        _launch_subprocess(
            build_flow_render_command(fdir, cfg),
            f"🎞️ Bước 2 Google Flow: Đang ghép các clip đã upload trong {Path(fdir).name}/flow_clips/...\n\n",
            switch_to_tab2_on_ok=True,
        )

    def stop_render() -> None:
        proc = proc_ref.get("proc")
        if proc is not None:
            proc.terminate()
            append_log("\n⏹ Đã gửi lệnh dừng tiến trình.\n")

    flow_prep_btn = ttk.Button(btn_frame, text="✨ TẠO PROMPT FLOW & AUDIO", command=start_flow_prep)
    flow_prep_btn.pack(side=tk.LEFT, padx=(0, 8))

    stop_btn = ttk.Button(btn_frame, text="⏹ Dừng", command=stop_render, state=tk.DISABLED)
    stop_btn.pack(side=tk.LEFT, padx=(0, 8))

    ttk.Button(btn_frame, text="💾 Lưu cấu hình", command=lambda: (save_all(), append_log("💾 Đã lưu API Key & cấu hình.\n"))).pack(
        side=tk.LEFT, padx=(0, 8)
    )
    ttk.Button(btn_frame, text="📂 Mở Workspace", command=lambda: open_folder(WORKSPACE_DIR)).pack(side=tk.RIGHT)

    # Progress & Log in Tab 1
    log_frame = ttk.LabelFrame(tab1, text="4. Tiến trình & Nhật ký trực tiếp", padding=8)
    log_frame.pack(fill=tk.BOTH, expand=True)

    prog_row = ttk.Frame(log_frame)
    prog_row.pack(fill=tk.X, pady=(0, 6))
    progress_lbl_var = tk.StringVar(value="Sẵn sàng — 0%")
    ttk.Label(prog_row, textvariable=progress_lbl_var, font=("Segoe UI", 9, "bold")).pack(anchor="w")
    progress_bar = ttk.Progressbar(prog_row, orient=tk.HORIZONTAL, mode="determinate", maximum=100)
    progress_bar.pack(fill=tk.X, pady=(3, 0))

    log_box = scrolledtext.ScrolledText(log_frame, height=9, state=tk.DISABLED, font=("Consolas", 9))
    log_box.pack(fill=tk.BOTH, expand=True)

    # === TAB 2: XEM PROMPT, UPLOAD VIDEO FLOW & XUẤT PHIM ===
    dir_row = ttk.Frame(tab2)
    dir_row.pack(fill=tk.X, pady=(0, 8))
    ttk.Label(dir_row, text="Thư mục dự án Flow:").pack(side=tk.LEFT, padx=(0, 6))
    ttk.Entry(dir_row, textvariable=flow_dir_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    def browse_flow_dir() -> None:
        p = filedialog.askdirectory(title="Chọn thư mục dự án Flow (workspace/flow_*)", initialdir=str(WORKSPACE_DIR))
        if p:
            flow_dir_var.set(p)
            _refresh_flow_tab()

    ttk.Button(dir_row, text="Chọn...", command=browse_flow_dir).pack(side=tk.LEFT)

    flow_status_var = tk.StringVar(value="Chưa có dự án Flow. Hãy chạy Bước 1 hoặc chọn thư mục.")
    ttk.Label(tab2, textvariable=flow_status_var, foreground="#0369a1", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 6))

    # Prompt viewer
    pv_frame = ttk.LabelFrame(tab2, text="1. Danh sách Prompt Google Flow (Copy từng Block sang Google Flow)", padding=8)
    pv_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

    prompt_preview = scrolledtext.ScrolledText(pv_frame, height=11, state=tk.DISABLED, font=("Consolas", 9), wrap=tk.WORD)
    prompt_preview.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    pv_btns = ttk.Frame(pv_frame)
    pv_btns.pack(fill=tk.X)

    def copy_all_prompts() -> None:
        fd = flow_dir_var.get().strip()
        pf = Path(fd) / "flow_prompts.txt" if fd else None
        if pf is None or not pf.exists():
            messagebox.showinfo("Chưa có Prompt", "Hãy chạy Bước 1 trước để tạo flow_prompts.txt.")
            return
        root.clipboard_clear()
        root.clipboard_append(pf.read_text(encoding="utf-8"))
        messagebox.showinfo("Đã copy", "Đã copy toàn bộ Prompt vào Clipboard! Giờ dán sang Google Flow để tạo clip nhé.")

    ttk.Button(pv_btns, text="📋 Copy Toàn Bộ Prompt", command=copy_all_prompts).pack(side=tk.LEFT, padx=(0, 8))
    ttk.Button(
        pv_btns,
        text="📄 Mở file flow_prompts.txt",
        command=lambda: open_folder(Path(flow_dir_var.get().strip()) / "flow_prompts.txt") if flow_dir_var.get().strip() else None,
    ).pack(side=tk.LEFT)

    # Upload Flow clips list
    up_frame = ttk.LabelFrame(tab2, text="2. Upload các video (.mp4) đã tạo từ Google Flow", padding=8)
    up_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 8))

    clips_listbox = tk.Listbox(up_frame, height=5, font=("Consolas", 9))
    clips_listbox.pack(fill=tk.X, pady=(0, 6))

    up_btns = ttk.Frame(up_frame)
    up_btns.pack(fill=tk.X)

    def upload_flow_clips() -> None:
        fd = flow_dir_var.get().strip()
        if not fd:
            messagebox.showwarning("Chưa có dự án Flow", "Hãy chạy Bước 1 hoặc chọn thư mục dự án Flow trước!")
            return
        files = filedialog.askopenfilenames(
            title="Chọn các video .mp4 đã tải từ Google Flow",
            filetypes=[("Video files", "*.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")],
        )
        if not files:
            return
        cdir = Path(fd) / "flow_clips"
        cdir.mkdir(parents=True, exist_ok=True)
        for fp in files:
            src_p = Path(fp)
            shutil.copy2(src_p, cdir / src_p.name)
        _refresh_flow_tab()

    def delete_selected_clip() -> None:
        fd = flow_dir_var.get().strip()
        sel = clips_listbox.curselection()
        if not fd or not sel:
            return
        item_txt = clips_listbox.get(sel[0])
        fname = item_txt.split(" (")[0].strip()
        target = Path(fd) / "flow_clips" / fname
        if target.exists():
            target.unlink()
        _refresh_flow_tab()

    ttk.Button(up_btns, text="📁 Upload Video Flow (.mp4)...", command=upload_flow_clips).pack(side=tk.LEFT, padx=(0, 8))
    ttk.Button(up_btns, text="🗑️ Xóa clip đã chọn", command=delete_selected_clip).pack(side=tk.LEFT)

    # Render & Result buttons in Tab 2
    out_btns = ttk.Frame(tab2)
    out_btns.pack(fill=tk.X)

    def open_latest_video() -> None:
        vid = last_video_ref.get("path")
        if vid and vid.exists():
            open_folder(vid)

    def copy_tiktok_caption() -> None:
        fd = flow_dir_var.get().strip()
        pf = Path(fd) / "post_info.txt" if fd else None
        if pf and pf.exists():
            root.clipboard_clear()
            root.clipboard_append(pf.read_text(encoding="utf-8"))
            messagebox.showinfo("Đã copy", "Đã copy Caption & Hashtag TikTok từ post_info.txt!")
        else:
            messagebox.showinfo("Chưa có file", "Hãy chạy ghép video xong để xuất post_info.txt.")

    flow_render_btn = ttk.Button(out_btns, text="🎬 GHÉP & XUẤT VIDEO HOÀN CHỈNH (<= 20 MB)", command=start_flow_render)
    flow_render_btn.pack(side=tk.LEFT, padx=(0, 8))
    play_btn = ttk.Button(out_btns, text="▶ Mở Video Vừa Tạo", command=open_latest_video, state=tk.DISABLED)
    play_btn.pack(side=tk.LEFT, padx=(0, 8))
    ttk.Button(out_btns, text="📋 Copy Caption TikTok", command=copy_tiktok_caption).pack(side=tk.LEFT, padx=(0, 8))
    ttk.Button(out_btns, text="📂 Mở thư mục", command=lambda: open_folder(Path(flow_dir_var.get().strip()) if flow_dir_var.get().strip() else WORKSPACE_DIR)).pack(side=tk.RIGHT)

    root.after(200, poll_logs)
    root.mainloop()


def _list_flow_run_dirs() -> List[str]:
    """Liệt kê các thư mục Google Flow trong workspace (mới nhất lên đầu)."""
    if not WORKSPACE_DIR.exists():
        return []
    dirs = [
        p for p in WORKSPACE_DIR.iterdir()
        if p.is_dir() and ((p / "flow_prompts.txt").exists() or (p / "flow_clips").exists())
    ]
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [str(p) for p in dirs]


def _read_flow_dir_state(flow_dir: str) -> tuple:
    """Đọc nội dung flow_prompts.txt, danh sách clip trong flow_clips/, post_info.txt và video thành phẩm."""
    fd = str(flow_dir or "").strip()
    if not fd:
        return ("Chưa chọn thư mục Flow Run.", "Chưa có clip nào.", "", None)
    p = Path(fd)
    prompts_txt = ""
    pf = p / "flow_prompts.txt"
    if pf.exists():
        prompts_txt = pf.read_text(encoding="utf-8", errors="ignore")
    else:
        prompts_txt = f"Chưa thấy {pf}. Hãy chạy Bước 1 để sinh prompt."

    clips_dir = p / "flow_clips"
    clips: List[Path] = []
    if clips_dir.exists():
        clips = sorted(
            [f for f in clips_dir.iterdir() if f.is_file() and f.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}],
            key=lambda x: x.name,
        )
    if clips:
        clips_txt = "\n".join(f"{i}. {c.name} ({c.stat().st_size / (1024 * 1024):.1f} MB)" for i, c in enumerate(clips, 1))
    else:
        clips_txt = f"Chưa có clip nào trong {clips_dir}"

    post_txt = ""
    post_f = p / "post_info.txt"
    if post_f.exists():
        post_txt = post_f.read_text(encoding="utf-8", errors="ignore")

    vid_path: Optional[str] = None
    for cand_name in ("final_master.mp4", "final_master_16x9.mp4"):
        cand = p / cand_name
        if cand.exists():
            vid_path = str(cand)
            break
    return (prompts_txt, clips_txt, post_txt, vid_path)


def run_web_ui(server_port: int = 7860, open_browser: bool = True) -> None:
    """Chạy giao diện Web Studio bằng Gradio (không cần python3-tk / sudo)."""
    import gradio as gr

    env_data = load_env_dict()
    cfg = load_app_config()
    cur_key = env_data.get("GEMINI_API_KEY", "")
    if cur_key == "YOUR_GEMINI_API_KEY_HERE":
        cur_key = ""

    voice_choices = [(label, val) for val, label in VOICE_OPTIONS]
    aspect_choices = [(label, val) for val, label in ASPECT_OPTIONS]
    sub_choices = [(label, val) for val, label in SUB_OPTIONS]
    flow_dirs = _list_flow_run_dirs()
    default_flow_dir = flow_dirs[0] if flow_dirs else ""
    init_prompts, init_clips, init_post, init_vid = _read_flow_dir_state(default_flow_dir)

    def _stream_subprocess(cmd: List[str], gemini_key: str):
        env = os.environ.copy()
        env["PYTHONPATH"] = f"{BASE_DIR}{os.pathsep}{env.get('PYTHONPATH', '')}"
        env["PYTHONIOENCODING"] = "utf-8"
        if gemini_key.strip():
            env["GEMINI_API_KEY"] = gemini_key.strip()
        proc = subprocess.Popen(
            cmd,
            cwd=str(BASE_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        lines: List[str] = []
        detected_dir = ""
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.append(line.rstrip("\n"))
            m_flow = re.search(r"FLOW_RUN_DIR=(.+)", line)
            if m_flow:
                detected_dir = m_flow.group(1).strip()
            yield "\n".join(lines[-120:]), detected_dir, None
        code = proc.wait()
        lines.append("\n✅ HOÀN TẤT!" if code == 0 else f"\n⚠️ Tiến trình dừng với mã lỗi: {code}")
        yield "\n".join(lines[-120:]), detected_dir, code

    def on_run_step1(
        gemini_key,
        topic,
        duration_mins,
        flow_block_secs,
        voice,
        aspect,
        bgm_mode,
        sub_style,
        sub_font,
        sub_font_size,
        max_mb,
    ):
        key = str(gemini_key or "").strip()
        if not key:
            yield "⚠️ Vui lòng nhập Gemini API Key trước khi chạy!", gr.update(), "", "", ""
            return
        save_env_keys({"GEMINI_API_KEY": key})
        new_cfg = {
            "topic": str(topic or "").strip() or "Bí mật lăng mộ Tần Thủy Hoàng",
            "duration_mins": float(duration_mins or 3.0),
            "voice": str(voice or "vanthanhthu"),
            "aspect": str(aspect or "9:16"),
            "sub_style": str(sub_style or "tiktok_white"),
            "sub_font": str(sub_font or "").strip(),
            "sub_font_size": int(sub_font_size or 0),
            "max_mb": float(max_mb or 20.0),
            "footage": "",
            "script_file": "",
        }
        save_app_config(new_cfg)
        cmd = build_flow_prep_command(new_cfg)
        if str(flow_block_secs or "").strip():
            cmd.extend(["--flow-block", str(flow_block_secs).strip()])
        if str(bgm_mode or "").strip():
            cmd.extend(["--bgm", str(bgm_mode).strip()])

        final_dir = ""
        for log_txt, detected_dir, code in _stream_subprocess(cmd, key):
            if detected_dir:
                final_dir = detected_dir
            if code is None:
                yield log_txt, gr.update(), gr.update(), gr.update(), gr.update()
            else:
                all_dirs = _list_flow_run_dirs()
                chosen = final_dir or (all_dirs[0] if all_dirs else "")
                p_txt, c_txt, post_txt, _ = _read_flow_dir_state(chosen)
                yield (
                    log_txt,
                    gr.update(choices=all_dirs, value=chosen),
                    p_txt,
                    c_txt,
                    post_txt,
                )

    def on_refresh_dir(flow_dir):
        all_dirs = _list_flow_run_dirs()
        chosen = str(flow_dir or "").strip() or (all_dirs[0] if all_dirs else "")
        p_txt, c_txt, post_txt, vid = _read_flow_dir_state(chosen)
        return gr.update(choices=all_dirs, value=chosen), p_txt, c_txt, post_txt, vid

    def _copy_paths_to_flow_clips(paths: List[Path], flow_dir: str) -> int:
        fd = str(flow_dir or "").strip()
        if not fd:
            return 0
        clips_dir = Path(fd) / "flow_clips"
        clips_dir.mkdir(parents=True, exist_ok=True)
        copied = 0
        for src in paths:
            if src.exists() and src.is_file():
                dst = clips_dir / src.name
                if src.resolve() != dst.resolve():
                    shutil.copy2(src, dst)
                copied += 1
        return copied

    def on_scan_source_dir(source_dir):
        sd = Path(str(source_dir or "").strip()).expanduser()
        if not sd.exists() or not sd.is_dir():
            return gr.update(choices=[], value=[]), f"⚠️ Không tìm thấy thư mục: {sd}"
        vids = sorted(
            [f for f in sd.iterdir() if f.is_file() and f.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not vids:
            return gr.update(choices=[], value=[]), f"Không có file video (.mp4/.mov/.mkv/.webm) trong {sd}"
        choices = [(f"{v.name} ({v.stat().st_size / (1024 * 1024):.1f} MB)", str(v)) for v in vids]
        return gr.update(choices=choices, value=[]), f"✅ Tìm thấy {len(vids)} video trong {sd}. Hãy tick chọn các clip bạn muốn dùng rồi bấm Chuyển hoặc Ghép luôn!"

    def on_select_all_scanned(source_dir):
        sd = Path(str(source_dir or "").strip()).expanduser()
        if not sd.exists() or not sd.is_dir():
            return gr.update()
        vids = sorted(
            [f for f in sd.iterdir() if f.is_file() and f.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        return gr.update(value=[str(v) for v in vids])

    def on_import_selected_from_dir(selected_paths, flow_dir):
        fd = str(flow_dir or "").strip()
        if not fd:
            return "⚠️ Hãy chọn hoặc tạo Thư mục Flow Run ở Bước 1 trước!"
        paths = [Path(p) for p in (selected_paths or [])]
        if paths:
            _copy_paths_to_flow_clips(paths, fd)
        _, c_txt, _, _ = _read_flow_dir_state(fd)
        return c_txt

    def on_upload_clips(files, flow_dir):
        fd = str(flow_dir or "").strip()
        if not fd:
            return "⚠️ Hãy chọn hoặc tạo Thư mục Flow Run ở Bước 1 trước khi upload clip."
        if files:
            paths = [Path(f if isinstance(f, str) else getattr(f, "name", str(f))) for f in files]
            _copy_paths_to_flow_clips(paths, fd)
        _, c_txt, _, _ = _read_flow_dir_state(fd)
        return c_txt

    def on_clear_clips(flow_dir):
        fd = str(flow_dir or "").strip()
        if not fd:
            return "Chưa chọn thư mục Flow Run."
        clips_dir = Path(fd) / "flow_clips"
        if clips_dir.exists():
            for f in clips_dir.iterdir():
                if f.is_file():
                    f.unlink()
        _, c_txt, _, _ = _read_flow_dir_state(fd)
        return c_txt

    def on_render_step2(gemini_key, flow_dir, uploaded_files, selected_dir_files, aspect, sub_style, sub_font, sub_font_size, max_mb):
        fd = str(flow_dir or "").strip()
        if not fd or not Path(fd).exists():
            yield "⚠️ Thư mục Flow Run không hợp lệ. Hãy chạy Bước 1 trước!", None, "", gr.update()
            return
        # Tự động chuyển mọi file đã upload hoặc đã tick chọn từ thư mục ngoài vào flow_clips/ trước khi ghép
        auto_paths: List[Path] = []
        for f in (uploaded_files or []):
            auto_paths.append(Path(f if isinstance(f, str) else getattr(f, "name", str(f))))
        for p in (selected_dir_files or []):
            auto_paths.append(Path(p))
        if auto_paths:
            _copy_paths_to_flow_clips(auto_paths, fd)
        _, c_txt, _, _ = _read_flow_dir_state(fd)

        render_cfg = {
            "aspect": str(aspect or "9:16"),
            "sub_style": str(sub_style or "tiktok_white"),
            "sub_font": str(sub_font or "").strip(),
            "sub_font_size": int(sub_font_size or 0),
            "max_mb": float(max_mb or 20.0),
        }
        cmd = build_flow_render_command(fd, render_cfg)
        for log_txt, _, code in _stream_subprocess(cmd, str(gemini_key or "")):
            if code is None:
                yield log_txt, None, gr.update(), c_txt
            else:
                _, c_txt_after, post_txt, vid = _read_flow_dir_state(fd)
                yield log_txt, vid, post_txt, c_txt_after

    studio_css = """
    :root, .dark, .gradio-container {
        --body-background-fill: #09090b !important;
        --background-fill-primary: #111116 !important;
        --background-fill-secondary: #18181f !important;
        --block-background-fill: #111116 !important;
        --block-border-color: #27272a !important;
        --block-label-background-fill: #18181f !important;
        --block-label-text-color: #a1a1aa !important;
        --block-title-text-color: #f4f4f5 !important;
        --body-text-color: #f4f4f5 !important;
        --body-text-color-subdued: #a1a1aa !important;
        --border-color-primary: #27272a !important;
        --border-color-accent: #3b82f6 !important;
        --input-background-fill: #18181f !important;
        --input-border-color: #2e2e38 !important;
        --input-placeholder-color: #71717a !important;
        --button-secondary-background-fill: #1f1f27 !important;
        --button-secondary-background-fill-hover: #272732 !important;
        --button-secondary-border-color: #32323e !important;
        --button-secondary-text-color: #f4f4f5 !important;
        --color-accent: #3b82f6 !important;
    }
    html, body, .gradio-container {
        background: #09090b !important; color: #f4f4f5 !important;
        max-width: 1320px !important; margin: 0 auto !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
    }
    .saas-topbar {
        display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px;
        background: #111116; border: 1px solid #27272a; border-radius: 14px;
        padding: 14px 20px; margin-bottom: 14px;
    }
    .saas-brand { display: flex; align-items: center; gap: 12px; }
    .saas-logo {
        background: #18181f; border: 1px solid #3b82f6;
        color: #60a5fa; font-weight: 800; font-size: 12.5px; padding: 6px 11px;
        border-radius: 8px; letter-spacing: 0.4px;
    }
    .saas-title { font-size: 17px; font-weight: 700; color: #fafafa !important; margin: 0; }
    .saas-sub { font-size: 12.5px; color: #a1a1aa !important; margin: 0; }
    .saas-steps { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .step-pill {
        background: #18181f; color: #d4d4d8; border: 1px solid #27272a;
        font-size: 12px; font-weight: 600; padding: 5px 12px; border-radius: 999px;
    }
    .step-pill b { color: #38bdf8; }
    .saas-card {
        background: #111116 !important; border: 1px solid #27272a !important;
        border-radius: 14px !important; padding: 14px 16px !important;
        margin-bottom: 12px !important;
    }
    .saas-card h4, .saas-card p, .saas-card span, .saas-card label {
        color: #e4e4e7 !important;
    }
    .primary-cta button {
        background: #2563eb !important; border: 1px solid #3b82f6 !important;
        color: #ffffff !important; font-weight: 600 !important; font-size: 14px !important;
        min-height: 44px !important; border-radius: 10px !important;
        transition: all 0.15s ease !important;
    }
    .primary-cta button:hover { background: #1d4ed8 !important; }
    .emerald-cta button {
        background: #059669 !important; border: 1px solid #10b981 !important;
        color: #ffffff !important; font-weight: 600 !important; font-size: 14px !important;
        min-height: 44px !important; border-radius: 10px !important;
        transition: all 0.15s ease !important;
    }
    .emerald-cta button:hover { background: #047857 !important; }
    .dark-log textarea {
        background: #050507 !important; color: #34d399 !important;
        border: 1px solid #27272a !important;
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace !important;
        font-size: 12px !important; border-radius: 10px !important;
    }
    """

    with gr.Blocks(title="wav2video — Google Flow Studio") as demo:
        gr.HTML(
            '<div class="saas-topbar">'
            '<div class="saas-brand">'
            '<span class="saas-logo">wav2video</span>'
            '<div><p class="saas-title">Google Flow Video Studio</p>'
            '<p class="saas-sub">Thiết kế kịch bản, giọng đọc & ghép clip AI sạch 100% bản quyền</p></div>'
            '</div>'
            '<div class="saas-steps">'
            '<span class="step-pill"><b>01</b> Tạo Prompt & Audio</span>'
            '<span class="step-pill"><b>02</b> Nạp Clip Google Flow</span>'
            '<span class="step-pill"><b>03</b> Ghép & Xuất Phim</span>'
            '</div>'
            '</div>'
        )

        with gr.Row(equal_height=False):
            # LEFT SIDEBAR: Cấu hình & Bước 1
            with gr.Column(scale=5, min_width=360):
                with gr.Group(elem_classes=["saas-card"]):
                    gr.Markdown("#### 01 · Thiết lập & Ý tưởng")
                    gemini_in = gr.Textbox(
                        label="Gemini API Key",
                        value=cur_key,
                        type="password",
                        placeholder="Dán GEMINI_API_KEY (tự lưu vào .env)...",
                    )
                    topic_in = gr.Textbox(
                        label="Chủ đề / Prompt Video",
                        value=str(cfg.get("topic", "Bí mật lăng mộ Tần Thủy Hoàng")),
                        placeholder="Ví dụ: Bí ẩn số Pi trong toán học...",
                        lines=2,
                    )

                with gr.Group(elem_classes=["saas-card"]):
                    gr.Markdown("#### 02 · Thông số sản xuất")
                    with gr.Row():
                        dur_in = gr.Number(label="Thời lượng (phút)", value=float(cfg.get("duration_mins", 3.0)), minimum=0.5, maximum=20.0)
                        block_in = gr.Dropdown(label="Block Flow", choices=[("8 giây", "8.0"), ("14 giây", "14.0")], value="8.0")
                    with gr.Row():
                        aspect_in = gr.Dropdown(label="Khổ video", choices=aspect_choices, value=str(cfg.get("aspect", "9:16")))
                        voice_in = gr.Dropdown(label="Giọng đọc AI", choices=voice_choices, value=str(cfg.get("voice", "vanthanhthu")))
                    with gr.Row():
                        sub_in = gr.Dropdown(label="Phụ đề", choices=sub_choices, value=str(cfg.get("sub_style", "tiktok_white")))
                        bgm_in = gr.Dropdown(
                            label="Nhạc nền",
                            choices=[("Synth (Không bản quyền)", "synth"), ("Không nhạc", "none")],
                            value="synth",
                        )
                    with gr.Accordion("Tùy chỉnh nâng cao (Font, Cỡ chữ, Dung lượng)", open=False):
                        font_in = gr.Textbox(label="Font chữ (trống = mặc định)", value=str(cfg.get("sub_font", "")))
                        with gr.Row():
                            font_size_in = gr.Number(label="Cỡ chữ (0 = tự động)", value=int(cfg.get("sub_font_size", 0) or 0), minimum=0, maximum=120)
                            max_mb_in = gr.Number(label="Giới hạn MB", value=float(cfg.get("max_mb", 20.0)), minimum=5.0, maximum=200.0)

                    step1_btn = gr.Button("✨ Bước 1: Tạo Prompt Flow & Audio", elem_classes=["primary-cta"])

                step1_log = gr.Textbox(label="Console Bước 1", lines=6, interactive=False, elem_classes=["dark-log"])

            # RIGHT MAIN WORKSPACE: Prompt, Nạp Video & Xuất Phim
            with gr.Column(scale=7, min_width=460):
                with gr.Group(elem_classes=["saas-card"]):
                    with gr.Row():
                        flow_dir_dd = gr.Dropdown(
                            label="Dự án Flow đang làm việc",
                            choices=flow_dirs,
                            value=default_flow_dir,
                            allow_custom_value=True,
                            scale=4,
                        )
                        refresh_btn = gr.Button("🔄 Làm mới", scale=1)

                    prompts_box = gr.Textbox(
                        label="Prompt Google Flow — Bấm Copy rồi dán sang Google Flow tạo video",
                        value=init_prompts,
                        lines=7,
                        buttons=["copy"],
                    )

                with gr.Group(elem_classes=["saas-card"]):
                    gr.Markdown("#### 03 · Nạp Clip Google Flow & Xuất Video")
                    with gr.Tabs():
                        with gr.Tab("📁 Kéo thả / Chọn nhiều file"):
                            upload_box = gr.Files(
                                label="Chọn nhiều file .mp4 cùng lúc (tự động chuyển vào dự án)",
                                file_types=[".mp4", ".mov", ".mkv", ".webm"],
                                file_count="multiple",
                            )
                        with gr.Tab("📂 Quét từ thư mục tải về"):
                            default_dl = str(Path.home() / "Downloads") if (Path.home() / "Downloads").exists() else str(Path.home())
                            with gr.Row():
                                source_dir_in = gr.Textbox(label="Đường dẫn thư mục", value=default_dl, scale=4)
                                scan_dir_btn = gr.Button("🔍 Quét", scale=1)
                            scan_status = gr.Markdown("")
                            folder_clips_cbg = gr.CheckboxGroup(
                                label="Tick các clip muốn dùng (tự chuyển vào dự án khi ghép)",
                                choices=[],
                                value=[],
                            )
                            with gr.Row():
                                select_all_btn = gr.Button("✅ Chọn tất cả", size="sm")
                                import_dir_btn = gr.Button("📥 Chuyển vào dự án", size="sm")

                    with gr.Row():
                        clips_box = gr.Textbox(label="Clip đã sẵn sàng trong dự án", value=init_clips, lines=3, interactive=False, scale=4)
                        clear_clips_btn = gr.Button("🗑️ Xóa hết", scale=1)

                    step2_btn = gr.Button("🎬 Bước 2: Ghép & Xuất Video Hoàn Chỉnh (<= 20 MB)", elem_classes=["emerald-cta"])
                    step2_log = gr.Textbox(label="Console Ghép Phim", lines=5, interactive=False, elem_classes=["dark-log"])

                with gr.Group(elem_classes=["saas-card"]):
                    with gr.Row():
                        video_out = gr.Video(label="Video thành phẩm", value=init_vid)
                        post_box = gr.Textbox(
                            label="Caption & Hashtag TikTok",
                            value=init_post,
                            lines=9,
                            buttons=["copy"],
                        )

        step1_btn.click(
            fn=on_run_step1,
            inputs=[gemini_in, topic_in, dur_in, block_in, voice_in, aspect_in, bgm_in, sub_in, font_in, font_size_in, max_mb_in],
            outputs=[step1_log, flow_dir_dd, prompts_box, clips_box, post_box],
        )
        refresh_btn.click(
            fn=on_refresh_dir,
            inputs=[flow_dir_dd],
            outputs=[flow_dir_dd, prompts_box, clips_box, post_box, video_out],
        )
        flow_dir_dd.change(
            fn=on_refresh_dir,
            inputs=[flow_dir_dd],
            outputs=[flow_dir_dd, prompts_box, clips_box, post_box, video_out],
        )
        upload_box.upload(
            fn=on_upload_clips,
            inputs=[upload_box, flow_dir_dd],
            outputs=[clips_box],
        )
        scan_dir_btn.click(
            fn=on_scan_source_dir,
            inputs=[source_dir_in],
            outputs=[folder_clips_cbg, scan_status],
        )
        select_all_btn.click(
            fn=on_select_all_scanned,
            inputs=[source_dir_in],
            outputs=[folder_clips_cbg],
        )
        import_dir_btn.click(
            fn=on_import_selected_from_dir,
            inputs=[folder_clips_cbg, flow_dir_dd],
            outputs=[clips_box],
        )
        clear_clips_btn.click(
            fn=on_clear_clips,
            inputs=[flow_dir_dd],
            outputs=[clips_box],
        )
        step2_btn.click(
            fn=on_render_step2,
            inputs=[gemini_in, flow_dir_dd, upload_box, folder_clips_cbg, aspect_in, sub_in, font_in, font_size_in, max_mb_in],
            outputs=[step2_log, video_out, post_box, clips_box],
        )

    print(f"🌐 Đang mở Google Flow Video Studio tại: http://127.0.0.1:{server_port}")
    demo.launch(server_name="127.0.0.1", server_port=server_port, inbrowser=open_browser, theme=gr.themes.Base(), css=studio_css)


def run_terminal_wizard() -> None:
    """Chế độ dự phòng trên Terminal khi hệ thống không có Tkinter (ví dụ Linux tối giản)."""
    print("=" * 72)
    print("🎬 wav2video — TRÌNH CẤU HÌNH NHANH (KHÔNG CẦN CODE)")
    print("=" * 72)

    env_data = load_env_dict()
    cfg = load_app_config()

    cur_key = env_data.get("GEMINI_API_KEY", "")
    if cur_key == "YOUR_GEMINI_API_KEY_HERE":
        cur_key = ""
    masked = f"{cur_key[:6]}...{cur_key[-4:]}" if len(cur_key) > 10 else "(chưa có)"
    new_key = input(f"1. Nhập Gemini API Key [{masked}] (Enter để giữ nguyên): ").strip()
    if new_key:
        save_env_keys({"GEMINI_API_KEY": new_key})
    elif not cur_key:
        print("⚠️ Chưa có GEMINI_API_KEY. Vui lòng nhập API Key hợp lệ trước khi chạy.")
        return

    new_topic = input(f"2. Nhập chủ đề / Prompt [{cfg['topic']}]: ").strip()
    if new_topic:
        cfg["topic"] = new_topic

    new_dur = input(f"3. Thời lượng phút [{cfg['duration_mins']}]: ").strip()
    if new_dur:
        try:
            cfg["duration_mins"] = float(new_dur)
        except ValueError:
            pass

    print("4. Chọn giọng đọc: vanthanhthu | review_phim | gen_z | giat_gan | nam_review | clone")
    new_voice = input(f"   Giọng đọc [{cfg['voice']}]: ").strip()
    if new_voice:
        cfg["voice"] = new_voice

    save_app_config(cfg)
    cmd = build_cli_command(cfg)
    print("\n🚀 Đang chạy lệnh tạo video...\n")
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{BASE_DIR}{os.pathsep}{env.get('PYTHONPATH', '')}"
    subprocess.run(cmd, cwd=str(BASE_DIR), env=env)


if __name__ == "__main__":
    if "--web" in sys.argv:
        run_web_ui()
    else:
        try:
            import tkinter  # noqa: F401
            run_gui_app()
        except Exception:
            try:
                import gradio  # noqa: F401
                run_web_ui()
            except Exception:
                run_terminal_wizard()

