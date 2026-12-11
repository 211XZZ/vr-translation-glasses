# 交付物

| 文件 | 说明 |
|---|---|
| `Verta-iOS-交付.zip` | 完整 iOS 工程（含测试），发给同事打包用 |
| `Verta-iOS-交付/` | 同上，解压后的目录 |
| `Verta-功能说明书.md` | App 功能说明书 |
| `Verta-图标.png` | 应用图标 1024×1024 |

重新打包：

```bash
cd .. && qlmanage -h >/dev/null 2>&1
rm -rf release/Verta-iOS-交付 release/Verta-iOS-交付.zip
mkdir -p release/Verta-iOS-交付
cp -R ios/VertaGlasses.xcodeproj ios/VertaGlasses ios/tests \
      ios/README.md ios/BUILD_FOR_PGYER.md ios/make_project.rb ios/make_icon.py \
      release/Verta-iOS-交付/
cd release && zip -qr Verta-iOS-交付.zip Verta-iOS-交付
```
