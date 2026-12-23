"""Mở Xưởng Dựng: chạy máy chủ trên máy này rồi mở trình duyệt."""

import socket
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from xuong.app import CONG, main

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows mặc định không in được tiếng Việt
    dia_chi = f"http://localhost:{CONG}/xuong/"
    with socket.socket() as s:
        dang_chay = s.connect_ex(("127.0.0.1", CONG)) == 0
    if "--khong-mo" not in sys.argv:
        threading.Timer(0 if dang_chay else 1.5, webbrowser.open, [dia_chi]).start()
    if dang_chay:
        print("Xưởng Dựng đang chạy sẵn:", dia_chi)
    else:
        print("Xưởng Dựng:", dia_chi, "\nĐóng cửa sổ này để tắt.")
        main()
