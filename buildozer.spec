[app]
title = Cabinet
package.name = cabinet
package.domain = org.example
source.dir = .
source.include_exts = py,json,png
source.exclude_patterns = wx_main.py,make_icon.py,fake*
version = 0.1
icon.filename = %(source.dir)s/icon.png
# 2.1.1 is pure Python; newer releases pull a wheel the Android build rejects
requirements = python3,kivy,pyjnius,charset-normalizer==2.1.1
orientation = landscape
fullscreen = 1
android.archs = arm64-v8a
android.accept_sdk_license = True
android.permissions = MANAGE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

[buildozer]
log_level = 2
