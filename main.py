import os
import threading
import time
import urllib.request

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.label import Label
from kivy.utils import platform

import server

PORT = 10000
LOCAL_URL = f"http://127.0.0.1:{PORT}/"


def configure_download_dir():
    if platform == "android":
        from android.storage import app_storage_path
        download_dir = os.path.join(app_storage_path(), "downloads")
    else:
        download_dir = os.path.join(server.BASE_DIR, "downloads")
    os.makedirs(download_dir, exist_ok=True)
    server.OUT_DIR = download_dir


def start_flask():
    server.app.run(
        host="127.0.0.1",
        port=PORT,
        debug=False,
        use_reloader=False,
        threaded=True,
    )


def wait_for_server(timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{LOCAL_URL}health", timeout=1):
                return True
        except Exception:
            time.sleep(0.2)
    return False


class WamdahApp(App):
    def build(self):
        configure_download_dir()
        threading.Thread(target=start_flask, daemon=True).start()
        Clock.schedule_once(self.open_webview, 0.3)
        return Label(text="Loading Wamdah...")

    def open_webview(self, _dt):
        wait_for_server()
        if platform != "android":
            import webbrowser
            webbrowser.open(LOCAL_URL)
            return

        from jnius import autoclass
        from android.runnable import run_on_ui_thread

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        WebView = autoclass("android.webkit.WebView")
        WebViewClient = autoclass("android.webkit.WebViewClient")
        DownloadManager = autoclass("android.app.DownloadManager")
        DownloadRequest = autoclass("android.app.DownloadManager$Request")
        Uri = autoclass("android.net.Uri")
        Environment = autoclass("android.os.Environment")
        Context = autoclass("android.content.Context")
        URLUtil = autoclass("android.webkit.URLUtil")

        @run_on_ui_thread
        def attach():
            activity = PythonActivity.mActivity
            webview = WebView(activity)
            settings = webview.getSettings()
            settings.setJavaScriptEnabled(True)
            settings.setDomStorageEnabled(True)
            webview.setWebViewClient(WebViewClient())

            def on_download(url, user_agent, content_disposition, mimetype, _length):
                req = DownloadRequest(Uri.parse(url))
                if mimetype:
                    req.setMimeType(mimetype)
                if user_agent:
                    req.addRequestHeader("User-Agent", user_agent)
                filename = URLUtil.guessFileName(url, content_disposition, mimetype)
                req.setTitle(filename)
                req.setNotificationVisibility(
                    DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
                )
                req.setDestinationInExternalPublicDir(
                    Environment.DIRECTORY_DOWNLOADS, filename
                )
                dm = activity.getSystemService(Context.DOWNLOAD_SERVICE)
                dm.enqueue(req)

            from jnius import PythonJavaClass, java_method

            class DownloadListener(PythonJavaClass):
                __javainterfaces__ = ["android/webkit/DownloadListener"]
                __javacontext__ = "app"

                @java_method("(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;J)V")
                def onDownloadStart(self, url, ua, cd, mime, length):
                    on_download(url, ua, cd, mime, length)

            self._dl_listener = DownloadListener()
            webview.setDownloadListener(self._dl_listener)
            webview.loadUrl(LOCAL_URL)
            activity.setContentView(webview)

        attach()


if __name__ == "__main__":
    WamdahApp().run()
