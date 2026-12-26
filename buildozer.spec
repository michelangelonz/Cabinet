[app]
title = Cabinet
package.name = cabinet
package.domain = org.example
source.dir = .
source.include_exts = py,json,png,zip
source.exclude_patterns = check_latest_mame.py,check_artwork.py,wx_main.py,make_icon.py,fake*
version = 0.1
icon.filename = %(source.dir)s/icon.png
requirements = python3,kivy,pyjnius,openssl,certifi
android.api = 35
orientation = landscape
fullscreen = 1
android.archs = arm64-v8a
android.accept_sdk_license = True
android.permissions = INTERNET,MANAGE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

[buildozer]
log_level = 2
