[app]
title = Wamdah
package.name = wamdah
package.domain = com.app
source.dir = .
source.include_exts = py,png,jpg,html,json,css,js
version = 1.0.0
requirements = python3,kivy,pyjnius,flask,flask-cors,yt-dlp,certifi
icon.filename = %(source.dir)s/icon-512.png
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.archs = arm64-v8a

[buildozer]
log_level = 2
warn_on_root = 1
