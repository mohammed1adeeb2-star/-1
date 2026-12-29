[app]
title = Wamdah
package.name = wamdah
package.domain = com.app
source.dir = .
source.include_exts = py,png,html,json
version = 1.0.0
requirements = python3,pyjnius,flask,werkzeug,jinja2,markupsafe,itsdangerous,click,blinker,flask-cors,yt-dlp,certifi
icon.filename = %(source.dir)s/icon-512.png
orientation = portrait
fullscreen = 0
p4a.bootstrap = webview
p4a.port = 10000
android.permissions = INTERNET
android.minapi = 29
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
