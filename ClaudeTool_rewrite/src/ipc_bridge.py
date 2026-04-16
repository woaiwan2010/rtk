"""
IPC Bridge - 进程间通信模块
实现 standalone GUI 进程和 MCP 进程之间的反馈请求转发。
使用 TCP socket + 长度前缀 JSON 协议。
"""

import json
import socket
import struct
import threading
import logging
import os
import time

logger = logging.getLogger(__name__)

IPC_PORT = 19788
IPC_LOCK_DIR = os.path.join(os.path.expanduser("~"), ".claude-tool")
IPC_PORT_FILE = os.path.join(IPC_LOCK_DIR, "ipc.port")


def _send_msg(sock, data):
    """发送长度前缀的 JSON 消息"""
    payload = json.dumps(data).encode("utf-8")
    sock.sendall(struct.pack(">I", len(payload)) + payload)


def _recv_msg(sock):
    """接收长度前缀的 JSON 消息"""
    raw_len = _recv_exactly(sock, 4)
    if not raw_len:
        return None
    msg_len = struct.unpack(">I", raw_len)[0]
    if msg_len > 52428800:  # 50MB 限制
        return None
    data = _recv_exactly(sock, msg_len)
    if not data:
        return None
    return json.loads(data.decode("utf-8"))


def _recv_exactly(sock, n):
    """精确接收 n 字节"""
    data = b""
    while len(data) < n:
        chunk = sock.recv(min(65536, n - len(data)))
        if not chunk:
            return None
        data += chunk
    return data


class IPCServer:
    """IPC 服务端 - 在 standalone 模式运行，接收 MCP 进程的反馈请求"""

    def __init__(self, gui_manager):
        self.gui_manager = gui_manager
        self.server_socket = None
        self.running = False
        self.port = IPC_PORT
        self._request_lock = threading.Lock()

    def start(self):
        """启动 IPC 服务，监听反馈请求"""
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(("127.0.0.1", self.port))
            self.server_socket.listen(5)
            self.server_socket.settimeout(2)
            self.running = True

            # 写入端口文件
            os.makedirs(IPC_LOCK_DIR, exist_ok=True)
            with open(IPC_PORT_FILE, "w") as f:
                f.write(str(self.port))

            thread = threading.Thread(target=self._accept_loop, daemon=True)
            thread.start()
            logger.info(f"IPC server listening on 127.0.0.1:{self.port}")
        except OSError as e:
            logger.warning(f"IPC server failed to start on port {self.port}: {e}")

    def _accept_loop(self):
        while self.running:
            try:
                client, addr = self.server_socket.accept()
                threading.Thread(target=self._handle_client, args=(client,), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logger.error(f"IPC accept error: {e}")

    def _handle_client(self, client):
        try:
            client.settimeout(3600)  # 1小时超时
            msg = _recv_msg(client)
            if not msg:
                client.close()
                return

            msg_type = msg.get("type", "")

            if msg_type == "ping":
                _send_msg(client, {"status": "ok"})
            elif msg_type == "request_feedback":
                summary = msg.get("summary", "")
                project_dir = msg.get("project_dir", "")
                try:
                    with self._request_lock:
                        text, images = self.gui_manager.request_feedback(summary, project_dir)
                    _send_msg(client, {
                        "type": "response",
                        "text": text,
                        "images": images,
                    })
                except Exception as e:
                    _send_msg(client, {"type": "error", "message": str(e)})
            else:
                _send_msg(client, {"type": "error", "message": f"unknown type: {msg_type}"})
        except Exception as e:
            logger.error(f"IPC handle client error: {e}")
        finally:
            try:
                client.close()
            except Exception:
                pass

    def stop(self):
        self.running = False
        try:
            if self.server_socket:
                self.server_socket.close()
        except Exception:
            pass
        try:
            os.remove(IPC_PORT_FILE)
        except Exception:
            pass
        logger.info("IPC server stopped")


class IPCClient:
    """IPC 客户端 - MCP 进程用来与已有 GUI 进程通信"""

    @staticmethod
    def is_server_running(max_retries=2, retry_delay=1):
        """检测是否有 IPC 服务在运行（通过发 ping 验证，支持重试）"""
        for attempt in range(max_retries):
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(2)
                sock.connect(("127.0.0.1", IPC_PORT))
                _send_msg(sock, {"type": "ping"})
                resp = _recv_msg(sock)
                sock.close()
                if resp and resp.get("status") == "ok":
                    return True
            except Exception:
                pass
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
        return False

    @staticmethod
    def request_feedback(summary, project_dir):
        """
        发送反馈请求到已有 GUI 进程。
        返回 (text, images_base64_list)
        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(7200)  # 2小时超时
        sock.connect(("127.0.0.1", IPC_PORT))
        _send_msg(sock, {
            "type": "request_feedback",
            "summary": summary,
            "project_dir": project_dir,
        })
        response = _recv_msg(sock)
        sock.close()

        if response:
            return response.get("text", ""), response.get("images", [])
        return "", []


class RemoteGUIManager:
    """
    远程 GUI 管理器 - 在 MCP 进程中使用，
    通过 IPC 将反馈请求转发到 standalone GUI 进程。
    """

    class _DefaultWindow:
        """模拟窗口对象，提供自动点击器所需的默认属性"""
        auto_allow_enabled = True
        auto_keep_enabled = False
        auto_retry_enabled = False

    def __init__(self):
        self.window = self._DefaultWindow()

    def request_feedback(self, summary, project_dir):
        return IPCClient.request_feedback(summary, project_dir)
